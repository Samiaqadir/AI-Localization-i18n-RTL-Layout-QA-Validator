"""Deterministic JSON/YAML locale parser, flattener, and parity validator (Rules R01-R05)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Optional

import yaml

from src.schema import Defect, DefectLocation, LocaleSummary, Severity, make_defect

RTL_LOCALES: frozenset[str] = frozenset(
    {"ar", "ur", "he", "iw", "fa", "ps", "sd", "yi", "dv", "ku", "ug"}
)

CLDR_PLURAL_ORDER: tuple[str, ...] = ("zero", "one", "two", "few", "many", "other")
CLDR_PLURAL_SET: frozenset[str] = frozenset(CLDR_PLURAL_ORDER)

CLDR_REQUIRED_CATEGORIES: dict[str, tuple[str, ...]] = {
    "ar": ("zero", "one", "two", "few", "many", "other"),
    "en": ("one", "other"),
    "de": ("one", "other"),
    "ur": ("one", "other"),
    "fr": ("one", "other"),
    "es": ("one", "other"),
    "it": ("one", "other"),
    "pt": ("one", "other"),
    "nl": ("one", "other"),
    "ru": ("one", "few", "many", "other"),
    "uk": ("one", "few", "many", "other"),
    "pl": ("one", "few", "many", "other"),
    "ja": ("other",),
    "zh": ("other",),
    "ko": ("other",),
    "tr": ("other",),
}

# Unicode block ranges expected for non-Latin RTL locales
SCRIPT_RANGES: dict[str, re.Pattern[str]] = {
    "ar": re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]"),
    "ur": re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]"),
    "fa": re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]"),
    "he": re.compile(r"[\u0590-\u05FF]"),
    "iw": re.compile(r"[\u0590-\u05FF]"),
}

_DOUBLE_BRACE_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}")
_DOLLAR_BRACE_RE = re.compile(r"\$\{([A-Za-z0-9_.-]+)\}")
_SINGLE_BRACE_RE = re.compile(r"\{([A-Za-z0-9_.-]+)(?:[:!][^{}]*)?\}")
_PRINTF_RE = re.compile(
    r"%(?:\(([A-Za-z0-9_]+)\))?(?:[0-9]+\$)?[#0\-+]*(?:\d+|\*)?(?:\.(?:\d+|\*))?[hlL]?[diouxXeEfFgGcrsa]"
)
_ICU_PLURAL_HEADER_RE = re.compile(
    r"\{([A-Za-z0-9_.-]+)\s*,\s*(?:plural|selectordinal|select)\s*,"
)
_ICU_CATEGORY_RE = re.compile(r"(?:^|[\s,}])(=0|=1|=2|zero|one|two|few|many|other)\s*\{")
_TODO_STUB_RE = re.compile(r"^\s*(?:TODO|FIXME|TBD|\[UNTRANSLATED\]|WIP)\b", re.IGNORECASE)
_VERSION_OR_NUMERIC_RE = re.compile(r"^(?:v?\d+(?:\.\d+)*|\d+(?:[.,]\d+)?%?|https?://\S+|\S+@\S+\.\S+)$")


@dataclass
class LocaleEntry:
    """Normalized representation of a flattened locale entry."""

    key_path: str
    kind: Literal["scalar", "plural_group", "icu_plural", "empty"]
    value: Optional[str] = None
    plural_forms: dict[str, str] = field(default_factory=dict)
    line: Optional[int] = None


@dataclass
class ParsedLocale:
    """Parsed locale file metadata and flattened entries."""

    locale: str
    base_lang: str
    file_path: Path
    display_path: str
    file_format: Literal["json", "yaml"]
    direction: Literal["ltr", "rtl"]
    raw_lines: list[str]
    entries: dict[str, LocaleEntry]
    parse_error: Optional[str] = None
    parse_error_line: Optional[int] = None
    is_empty_file: bool = False

    def get_text(self, key_path: str) -> Optional[str]:
        """Return representative text for a key path (scalar value or 'other'/'one' plural branch)."""
        entry = self.entries.get(key_path)
        if not entry:
            return None
        if entry.kind == "plural_group":
            return entry.plural_forms.get("other") or next(iter(entry.plural_forms.values()), None)
        return entry.value


def normalize_base_lang(locale_code: str) -> str:
    """Extract primary ISO language tag (e.g., 'ur-PK' -> 'ur')."""
    return re.split(r"[-_]", locale_code.strip().lower())[0]


def infer_direction(locale_code: str) -> Literal["ltr", "rtl"]:
    """Infer writing direction from a BCP-47 locale tag."""
    return "rtl" if normalize_base_lang(locale_code) in RTL_LOCALES else "ltr"


def get_required_plural_categories(locale_code: str) -> tuple[str, ...]:
    """Return required CLDR cardinal plural categories for the locale."""
    base = normalize_base_lang(locale_code)
    return CLDR_REQUIRED_CATEGORIES.get(base, ("one", "other"))


def _locate_key_line(raw_lines: list[str], key_path: str) -> Optional[int]:
    """Best-effort 1-based line lookup walking nested segments top-down."""
    if not raw_lines:
        return None
    segments = key_path.split(".")
    search_start = 0
    found_line: Optional[int] = None

    for seg in segments:
        json_pat = re.compile(rf'^\s*"{re.escape(seg)}"\s*:')
        yaml_pat = re.compile(rf"^\s*['\"]?{re.escape(seg)}['\"]?\s*:")
        matched = False
        for idx in range(search_start, len(raw_lines)):
            line_text = raw_lines[idx]
            if json_pat.search(line_text) or yaml_pat.search(line_text):
                found_line = idx + 1
                search_start = idx + 1
                matched = True
                break
        if not matched:
            return found_line
    return found_line


def flatten_locale_dict(
    data: dict[str, Any],
    raw_lines: Optional[list[str]] = None,
) -> dict[str, LocaleEntry]:
    """Flatten nested locale mapping (arbitrary depth) while preserving CLDR plural groups."""
    lines = raw_lines or []
    entries: dict[str, LocaleEntry] = {}

    def _walk(node: Any, prefix: str) -> None:
        if isinstance(node, dict):
            for key, val in node.items():
                key_str = str(key)
                full_key = f"{prefix}.{key_str}" if prefix else key_str

                if isinstance(val, dict):
                    child_keys = {str(k) for k in val.keys()}
                    if child_keys and child_keys.issubset(CLDR_PLURAL_SET) and all(
                        isinstance(v, (str, int, float)) or v is None for v in val.values()
                    ):
                        forms = {
                            str(k): ("" if v is None else str(v))
                            for k, v in val.items()
                        }
                        entries[full_key] = LocaleEntry(
                            key_path=full_key,
                            kind="plural_group",
                            plural_forms=forms,
                            line=_locate_key_line(lines, full_key),
                        )
                    else:
                        _walk(val, full_key)
                elif isinstance(val, list):
                    for idx, item in enumerate(val):
                        _walk(item, f"{full_key}.{idx}")
                elif val is None:
                    entries[full_key] = LocaleEntry(
                        key_path=full_key,
                        kind="empty",
                        value="",
                        line=_locate_key_line(lines, full_key),
                    )
                else:
                    text_val = str(val)
                    if not text_val.strip():
                        kind: Literal["scalar", "plural_group", "icu_plural", "empty"] = "empty"
                    elif _ICU_PLURAL_HEADER_RE.search(text_val):
                        kind = "icu_plural"
                    else:
                        kind = "scalar"
                    entries[full_key] = LocaleEntry(
                        key_path=full_key,
                        kind=kind,
                        value=text_val,
                        line=_locate_key_line(lines, full_key),
                    )
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                _walk(item, f"{prefix}.{idx}" if prefix else str(idx))
        elif prefix:
            text_val = "" if node is None else str(node)
            entries[prefix] = LocaleEntry(
                key_path=prefix,
                kind="empty" if not text_val.strip() else "scalar",
                value=text_val,
                line=_locate_key_line(lines, prefix),
            )

    _walk(data, "")
    return entries


def load_locale_file(file_path: Path, root_dir: Optional[Path] = None) -> ParsedLocale:
    """Load and flatten a JSON or YAML locale resource file gracefully without crashing."""
    suffix = file_path.suffix.lower()
    if suffix == ".json":
        file_format: Literal["json", "yaml"] = "json"
    elif suffix in {".yaml", ".yml"}:
        file_format = "yaml"
    else:
        raise ValueError(f"Unsupported locale file extension: {file_path}")

    locale_code = file_path.stem
    display_path = (
        file_path.relative_to(root_dir).as_posix()
        if root_dir and file_path.is_relative_to(root_dir)
        else file_path.as_posix()
    )

    raw_text = file_path.read_text(encoding="utf-8-sig")
    raw_lines = raw_text.splitlines()

    if not raw_text.strip():
        return ParsedLocale(
            locale=locale_code,
            base_lang=normalize_base_lang(locale_code),
            file_path=file_path,
            display_path=display_path,
            file_format=file_format,
            direction=infer_direction(locale_code),
            raw_lines=raw_lines,
            entries={},
            is_empty_file=True,
        )

    parse_error: Optional[str] = None
    parse_error_line: Optional[int] = None
    data: Any = None

    try:
        if file_format == "json":
            data = json.loads(raw_text)
        else:
            data = yaml.safe_load(raw_text)
    except json.JSONDecodeError as exc:
        parse_error = f"JSONDecodeError: {exc.msg} (line {exc.lineno}, col {exc.colno})"
        parse_error_line = exc.lineno
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        parse_error_line = (mark.line + 1) if mark is not None else 1
        parse_error = f"YAMLError: {exc}"

    if parse_error:
        return ParsedLocale(
            locale=locale_code,
            base_lang=normalize_base_lang(locale_code),
            file_path=file_path,
            display_path=display_path,
            file_format=file_format,
            direction=infer_direction(locale_code),
            raw_lines=raw_lines,
            entries={},
            parse_error=parse_error,
            parse_error_line=parse_error_line,
        )

    if data is None:
        return ParsedLocale(
            locale=locale_code,
            base_lang=normalize_base_lang(locale_code),
            file_path=file_path,
            display_path=display_path,
            file_format=file_format,
            direction=infer_direction(locale_code),
            raw_lines=raw_lines,
            entries={},
            is_empty_file=True,
        )

    if not isinstance(data, dict):
        return ParsedLocale(
            locale=locale_code,
            base_lang=normalize_base_lang(locale_code),
            file_path=file_path,
            display_path=display_path,
            file_format=file_format,
            direction=infer_direction(locale_code),
            raw_lines=raw_lines,
            entries={},
            parse_error=f"Invalid locale root type '{type(data).__name__}'; expected object/mapping.",
            parse_error_line=1,
        )

    entries = flatten_locale_dict(data, raw_lines=raw_lines)
    return ParsedLocale(
        locale=locale_code,
        base_lang=normalize_base_lang(locale_code),
        file_path=file_path,
        display_path=display_path,
        file_format=file_format,
        direction=infer_direction(locale_code),
        raw_lines=raw_lines,
        entries=entries,
        is_empty_file=(len(entries) == 0),
    )


def _extract_icu_branch_bodies(text: str) -> list[str]:
    """Extract inner branch bodies from an ICU plural/select expression."""
    bodies: list[str] = []
    for header in _ICU_PLURAL_HEADER_RE.finditer(text):
        pos = header.end()
        n = len(text)
        # Scan until matching outer '}' of the ICU block
        while pos < n:
            while pos < n and text[pos] in " \t\r\n,":
                pos += 1
            if pos >= n or text[pos] == "}":
                break
            # Read branch selector like 'one', 'other', '=0'
            open_b = text.find("{", pos)
            if open_b == -1:
                break
            depth = 1
            j = open_b + 1
            while j < n and depth > 0:
                if text[j] == "{":
                    depth += 1
                elif text[j] == "}":
                    depth -= 1
                j += 1
            if depth == 0:
                bodies.append(text[open_b + 1 : j - 1])
            pos = j
    return bodies


def analyze_placeholders(text: str) -> tuple[list[str], list[str]]:
    """Extract canonical placeholders and detect malformed/unbalanced delimiters.

    Supports single-brace `{var}`, double-brace `{{var}}`, `$var`/`${var}`,
    printf (`%s`, `%d`, `%(name)s`), and ICU MessageFormat plurals (`{count, plural, ...}`).
    """
    errors: list[str] = []
    tokens: list[str] = []
    is_icu = bool(_ICU_PLURAL_HEADER_RE.search(text))

    if is_icu:
        icu_vars = _ICU_PLURAL_HEADER_RE.findall(text)
        tokens.extend(f"{{{v}}}" for v in icu_vars)

    # Check curly-brace balance outside valid double-braces
    i = 0
    depth = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "{":
            if i + 1 < n and text[i + 1] == "{":
                close_idx = text.find("}}", i + 2)
                if close_idx == -1:
                    errors.append(f"Unclosed double-brace placeholder near '{text[i:i+20]}'")
                    break
                i = close_idx + 2
                continue
            depth += 1
            if i + 1 < n and text[i + 1] == "}":
                errors.append("Empty '{}' placeholder detected")
        elif ch == "}":
            if depth == 0:
                errors.append(f"Unmatched closing '}}' near '{text[max(0, i-12):i+5]}'")
            else:
                depth -= 1
        i += 1
    if depth > 0:
        errors.append(f"Unclosed '{{' placeholder ({depth} unclosed brace(s))")

    # Mask double braces and dollar braces before scanning single braces
    masked = text
    for match in _DOUBLE_BRACE_RE.finditer(text):
        tokens.append(f"{{{{{match.group(1)}}}}}")
    masked = _DOUBLE_BRACE_RE.sub(" ", masked)

    for match in _DOLLAR_BRACE_RE.finditer(masked):
        tokens.append(f"${{{match.group(1)}}}")
    masked = _DOLLAR_BRACE_RE.sub(" ", masked)

    if is_icu:
        for branch in _extract_icu_branch_bodies(masked):
            for match in _SINGLE_BRACE_RE.finditer(branch):
                tokens.append(f"{{{match.group(1)}}}")
    else:
        for match in _SINGLE_BRACE_RE.finditer(masked):
            tokens.append(f"{{{match.group(1)}}}")

    for match in _PRINTF_RE.finditer(text):
        tokens.append(match.group(0))

    seen: set[str] = set()
    ordered_tokens: list[str] = []
    for tok in tokens:
        if tok not in seen:
            seen.add(tok)
            ordered_tokens.append(tok)
    return ordered_tokens, errors


def _is_non_translatable(text: str) -> bool:
    """Return True for numbers, versions, URLs, emails, or pure placeholder templates."""
    stripped = text.strip()
    if not stripped:
        return True
    if _VERSION_OR_NUMERIC_RE.match(stripped):
        return True
    without_vars = _DOUBLE_BRACE_RE.sub("", stripped)
    without_vars = _DOLLAR_BRACE_RE.sub("", without_vars)
    without_vars = _SINGLE_BRACE_RE.sub("", without_vars)
    without_vars = _PRINTF_RE.sub("", without_vars)
    return not any(ch.isalpha() for ch in without_vars)


def _strip_placeholders_for_script_check(text: str) -> str:
    """Remove placeholders, ICU syntax headers, and URLs before testing target script characters."""
    if _ICU_PLURAL_HEADER_RE.search(text):
        bodies = _extract_icu_branch_bodies(text)
        text = " ".join(bodies) if bodies else text
    cleaned = _DOUBLE_BRACE_RE.sub(" ", text)
    cleaned = _DOLLAR_BRACE_RE.sub(" ", cleaned)
    cleaned = _SINGLE_BRACE_RE.sub(" ", cleaned)
    cleaned = _PRINTF_RE.sub(" ", cleaned)
    cleaned = re.sub(r"https?://\S+", " ", cleaned)
    return cleaned


def validate_locales(
    baseline: ParsedLocale,
    targets: list[ParsedLocale],
    *,
    expansion_threshold: float = 0.40,
    start_defect_index: int = 1,
) -> tuple[list[Defect], list[LocaleSummary], int]:
    """Run deterministic rules R01-R05 across all target locales against baseline."""
    defects: list[Defect] = []
    summaries: list[LocaleSummary] = []
    next_id = start_defect_index

    def add_defect(**kwargs: Any) -> None:
        nonlocal next_id
        defect_id = f"DEF-{next_id:04d}"
        next_id += 1
        defects.append(make_defect(defect_id=defect_id, **kwargs))

    if baseline.parse_error:
        add_defect(
            rule_id="R01",
            severity=Severity.CRITICAL,
            message=f"Malformed baseline file '{baseline.display_path}': {baseline.parse_error}",
            location=DefectLocation(
                file=baseline.display_path,
                locale=baseline.locale,
                key_path="__parse_error__",
                line=baseline.parse_error_line or 1,
            ),
            metrics={"issue": "parse_error", "error": baseline.parse_error},
        )
        return defects, summaries, next_id

    baseline_keys = set(baseline.entries.keys())
    total_baseline = len(baseline_keys)

    for target in targets:
        locale_defect_start = len(defects)

        if target.parse_error:
            add_defect(
                rule_id="R01",
                severity=Severity.CRITICAL,
                message=f"Malformed locale file '{target.display_path}': {target.parse_error}",
                location=DefectLocation(
                    file=target.display_path,
                    locale=target.locale,
                    key_path="__parse_error__",
                    line=target.parse_error_line or 1,
                ),
                metrics={"issue": "parse_error", "error": target.parse_error},
            )
            summaries.append(
                LocaleSummary(
                    locale=target.locale,
                    file=target.display_path,
                    format=target.file_format,
                    direction=target.direction,
                    total_baseline_keys=total_baseline,
                    present_keys=0,
                    missing_keys=total_baseline,
                    key_parity_pct=0.0,
                    defect_count=1,
                    defects_by_rule={"R01": 1},
                )
            )
            continue

        if target.is_empty_file and total_baseline > 0:
            add_defect(
                rule_id="R01",
                severity=Severity.HIGH,
                message=f"Locale file '{target.display_path}' is empty (0 keys vs {total_baseline} baseline keys).",
                location=DefectLocation(
                    file=target.display_path,
                    locale=target.locale,
                    key_path="__root__",
                    line=1,
                ),
                metrics={"issue": "empty_locale_file", "total_baseline_keys": total_baseline},
            )

        target_keys = set(target.entries.keys())
        missing_keys = sorted(baseline_keys - target_keys)
        orphan_keys = sorted(target_keys - baseline_keys)
        present_count = len(baseline_keys & target_keys)

        # R01: Missing keys
        for key in missing_keys:
            base_entry = baseline.entries[key]
            base_repr = (
                json.dumps(base_entry.plural_forms, ensure_ascii=False)
                if base_entry.kind == "plural_group"
                else base_entry.value
            )
            add_defect(
                rule_id="R01",
                severity=Severity.HIGH,
                message=f"Missing key '{key}' in locale '{target.locale}' (present in baseline '{baseline.locale}').",
                location=DefectLocation(
                    file=target.display_path,
                    locale=target.locale,
                    key_path=key,
                ),
                baseline_value=base_repr,
                actual_value=None,
                metrics={"issue": "missing_key"},
            )

        # R01: Orphan keys
        for key in orphan_keys:
            target_entry = target.entries[key]
            add_defect(
                rule_id="R01",
                severity=Severity.MEDIUM,
                message=f"Orphan key '{key}' in locale '{target.locale}' does not exist in baseline '{baseline.locale}'.",
                location=DefectLocation(
                    file=target.display_path,
                    locale=target.locale,
                    key_path=key,
                    line=target_entry.line,
                ),
                baseline_value=None,
                actual_value=target.get_text(key),
                metrics={"issue": "orphan_key"},
            )

        # Evaluate shared keys across R01 (empty), R02, R03, R04, R05
        for key in sorted(baseline_keys & target_keys):
            base_entry = baseline.entries[key]
            tgt_entry = target.entries[key]
            loc = DefectLocation(
                file=target.display_path,
                locale=target.locale,
                key_path=key,
                line=tgt_entry.line,
            )

            if tgt_entry.kind == "empty" and base_entry.kind != "empty":
                add_defect(
                    rule_id="R01",
                    severity=Severity.HIGH,
                    message=f"Key '{key}' in locale '{target.locale}' has an empty or null value.",
                    location=loc,
                    baseline_value=baseline.get_text(key),
                    actual_value="",
                    metrics={"issue": "empty_value"},
                )
                continue

            if base_entry.kind == "plural_group":
                if tgt_entry.kind != "plural_group":
                    add_defect(
                        rule_id="R03",
                        severity=Severity.HIGH,
                        message=(
                            f"Key '{key}' is a plural group in baseline '{baseline.locale}' "
                            f"but a flat '{tgt_entry.kind}' value in '{target.locale}'."
                        ),
                        location=loc,
                        baseline_value=json.dumps(base_entry.plural_forms, ensure_ascii=False),
                        actual_value=tgt_entry.value,
                        metrics={"issue": "non_plural_target"},
                    )
                    continue

                required_cats = get_required_plural_categories(target.locale)
                missing_cats = [
                    cat
                    for cat in required_cats
                    if cat not in tgt_entry.plural_forms or not tgt_entry.plural_forms[cat].strip()
                ]
                if missing_cats:
                    add_defect(
                        rule_id="R03",
                        severity=Severity.HIGH,
                        message=(
                            f"Plural key '{key}' in '{target.locale}' is missing CLDR plural "
                            f"categor{'y' if len(missing_cats) == 1 else 'ies'}: {', '.join(missing_cats)}."
                        ),
                        location=loc,
                        baseline_value=json.dumps(base_entry.plural_forms, ensure_ascii=False),
                        actual_value=json.dumps(tgt_entry.plural_forms, ensure_ascii=False),
                        metrics={
                            "required_categories": list(required_cats),
                            "present_categories": list(tgt_entry.plural_forms.keys()),
                            "missing_categories": missing_cats,
                        },
                    )

                ref_base_form = (
                    base_entry.plural_forms.get("other")
                    or base_entry.plural_forms.get("one")
                    or ""
                )
                base_tokens, _ = analyze_placeholders(ref_base_form)
                for cat, form_text in tgt_entry.plural_forms.items():
                    branch_loc = DefectLocation(
                        file=target.display_path,
                        locale=target.locale,
                        key_path=f"{key}.{cat}",
                        line=_locate_key_line(target.raw_lines, f"{key}.{cat}") or tgt_entry.line,
                    )
                    _check_scalar_rules(
                        base_text=base_entry.plural_forms.get(cat, ref_base_form),
                        target_text=form_text,
                        base_tokens=base_tokens,
                        baseline=baseline,
                        target=target,
                        location=branch_loc,
                        expansion_threshold=expansion_threshold,
                        add_defect=add_defect,
                    )
                continue

            # ICU plural string check
            if base_entry.kind == "icu_plural" or tgt_entry.kind == "icu_plural":
                tgt_text = tgt_entry.value or ""
                required_cats = get_required_plural_categories(target.locale)
                found_icu_cats = set(_ICU_CATEGORY_RE.findall(tgt_text))
                # Map exact numeric ICU selectors (=0, =1, =2) to CLDR equivalents if provided
                effective_cats = set(found_icu_cats)
                if "=0" in found_icu_cats:
                    effective_cats.add("zero")
                if "=1" in found_icu_cats:
                    effective_cats.add("one")
                if "=2" in found_icu_cats:
                    effective_cats.add("two")

                missing_icu = [c for c in required_cats if c not in effective_cats]
                if missing_icu:
                    add_defect(
                        rule_id="R03",
                        severity=Severity.HIGH,
                        message=(
                            f"ICU plural expression at '{key}' in '{target.locale}' is missing "
                            f"categories: {', '.join(missing_icu)}."
                        ),
                        location=loc,
                        baseline_value=base_entry.value,
                        actual_value=tgt_text,
                        metrics={"missing_categories": missing_icu},
                    )

            base_text = base_entry.value or ""
            tgt_text = tgt_entry.value or ""
            base_tokens, _ = analyze_placeholders(base_text)
            _check_scalar_rules(
                base_text=base_text,
                target_text=tgt_text,
                base_tokens=base_tokens,
                baseline=baseline,
                target=target,
                location=loc,
                expansion_threshold=expansion_threshold,
                add_defect=add_defect,
            )

        locale_defects = defects[locale_defect_start:]
        by_rule: dict[str, int] = {}
        for d in locale_defects:
            by_rule[d.rule_id] = by_rule.get(d.rule_id, 0) + 1

        parity_pct = round((present_count / total_baseline) * 100.0, 2) if total_baseline else 100.0
        summaries.append(
            LocaleSummary(
                locale=target.locale,
                file=target.display_path,
                format=target.file_format,
                direction=target.direction,
                total_baseline_keys=total_baseline,
                present_keys=present_count,
                missing_keys=len(missing_keys),
                key_parity_pct=parity_pct,
                defect_count=len(locale_defects),
                defects_by_rule=dict(sorted(by_rule.items())),
            )
        )

    return defects, summaries, next_id


def _check_scalar_rules(
    *,
    base_text: str,
    target_text: str,
    base_tokens: list[str],
    baseline: ParsedLocale,
    target: ParsedLocale,
    location: DefectLocation,
    expansion_threshold: float,
    add_defect: Any,
) -> None:
    """Apply R02 (placeholders), R04 (untranslated/script), and R05 (>40% expansion)."""
    target_tokens, syntax_errors = analyze_placeholders(target_text)
    base_set = set(base_tokens)
    target_set = set(target_tokens)
    missing_ph = sorted(base_set - target_set)
    extra_ph = sorted(target_set - base_set)

    if syntax_errors or missing_ph or extra_ph:
        reasons: list[str] = []
        if syntax_errors:
            reasons.append("; ".join(syntax_errors))
        if missing_ph:
            reasons.append(f"missing placeholder(s): {', '.join(missing_ph)}")
        if extra_ph:
            reasons.append(f"unexpected placeholder(s): {', '.join(extra_ph)}")
        add_defect(
            rule_id="R02",
            severity=Severity.CRITICAL,
            message=f"Placeholder integrity error at '{location.key_path}' in '{target.locale}': {'; '.join(reasons)}.",
            location=location,
            baseline_value=base_text,
            actual_value=target_text,
            metrics={
                "expected_placeholders": base_tokens,
                "actual_placeholders": target_tokens,
                "missing_placeholders": missing_ph,
                "unexpected_placeholders": extra_ph,
                "syntax_errors": syntax_errors,
            },
        )

    untranslated_flagged = False
    if not _is_non_translatable(base_text):
        if _TODO_STUB_RE.search(target_text):
            untranslated_flagged = True
            add_defect(
                rule_id="R04",
                severity=Severity.HIGH,
                message=f"Translation stub marker found at '{location.key_path}' in '{target.locale}'.",
                location=location,
                baseline_value=base_text,
                actual_value=target_text,
                metrics={"issue": "todo_stub"},
            )
        elif target.base_lang != baseline.base_lang and target_text.strip() == base_text.strip():
            untranslated_flagged = True
            add_defect(
                rule_id="R04",
                severity=Severity.HIGH,
                message=f"Untranslated text at '{location.key_path}' in '{target.locale}' matches baseline verbatim.",
                location=location,
                baseline_value=base_text,
                actual_value=target_text,
                metrics={"issue": "identical_to_baseline"},
            )
        elif target.base_lang in SCRIPT_RANGES:
            cleaned = _strip_placeholders_for_script_check(target_text)
            alpha_chars = [ch for ch in cleaned if ch.isalpha()]
            if len(alpha_chars) >= 3 and not SCRIPT_RANGES[target.base_lang].search(cleaned):
                untranslated_flagged = True
                add_defect(
                    rule_id="R04",
                    severity=Severity.HIGH,
                    message=(
                        f"String at '{location.key_path}' in non-Latin locale '{target.locale}' "
                        f"contains only non-target script characters."
                    ),
                    location=location,
                    baseline_value=base_text,
                    actual_value=target_text,
                    metrics={"issue": "unexpected_script", "expected_lang": target.base_lang},
                )

    base_len = len(base_text.strip())
    tgt_len = len(target_text.strip())
    if not untranslated_flagged and base_len >= 2 and tgt_len > 0:
        ratio = (tgt_len - base_len) / base_len
        if ratio > expansion_threshold:
            severity = Severity.HIGH if (ratio > 0.75 or base_len <= 20) else Severity.MEDIUM
            add_defect(
                rule_id="R05",
                severity=severity,
                message=(
                    f"String expansion overflow at '{location.key_path}' in '{target.locale}': "
                    f"+{ratio * 100:.1f}% ({base_len} -> {tgt_len} chars, limit +{expansion_threshold * 100:.0f}%)."
                ),
                location=location,
                baseline_value=base_text,
                actual_value=target_text,
                metrics={
                    "baseline_len": base_len,
                    "target_len": tgt_len,
                    "expansion_ratio": round(ratio, 4),
                    "expansion_pct": round(ratio * 100.0, 1),
                    "threshold_pct": round(expansion_threshold * 100.0, 1),
                },
            )
