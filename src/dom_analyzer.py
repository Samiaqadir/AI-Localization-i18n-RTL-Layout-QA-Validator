"""BeautifulSoup HTML/CSS directional, RTL layout, and overflow analyzer (Rules R06-R09)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from bs4 import BeautifulSoup, Tag

from src.locale_parser import ParsedLocale, RTL_LOCALES, normalize_base_lang
from src.schema import Defect, DefectLocation, Severity, TemplateSummary, make_defect

PHYSICAL_PROP_MAP: dict[str, str] = {
    "margin-left": "margin-inline-start",
    "margin-right": "margin-inline-end",
    "padding-left": "padding-inline-start",
    "padding-right": "padding-inline-end",
    "border-left": "border-inline-start",
    "border-left-width": "border-inline-start-width",
    "border-left-style": "border-inline-start-style",
    "border-left-color": "border-inline-start-color",
    "border-right": "border-inline-end",
    "border-right-width": "border-inline-end-width",
    "border-right-style": "border-inline-end-style",
    "border-right-color": "border-inline-end-color",
    "border-top-left-radius": "border-start-start-radius",
    "border-bottom-left-radius": "border-end-start-radius",
    "border-top-right-radius": "border-start-end-radius",
    "border-bottom-right-radius": "border-end-end-radius",
}

PHYSICAL_FLOAT_CLEAR_MAP: dict[str, str] = {
    "left": "inline-start",
    "right": "inline-end",
}

PHYSICAL_OFFSET_MAP: dict[str, str] = {
    "left": "inset-inline-start",
    "right": "inset-inline-end",
}

_PX_RE = re.compile(r"^(\d+(?:\.\d+)?)px$", re.IGNORECASE)
_DYNAMIC_TEMPLATE_RE = re.compile(r"\{\{.*?\}\}|\$\{.*?\}|<%.*?%>")
_BIDI_EMBEDDED_LTR_RE = re.compile(
    r"(?:"
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
    r"|\+\d[\d\s\-()]{6,}\d"
    r"|https?://\S+"
    r"|(?:[$€£¥]\s*\d[\d,]*(?:\.\d+)?)"
    r"|\b[A-Z]{2,}-\d+\b"
    r"|\b\d[\d,.:/-]*\d%?\b"
    r")"
)
_TEMPLATE_VAR_RE = re.compile(r"\{\{.*?\}\}|\{[^{}]+\}|\$\{[^{}]+\}")
_DIRECTIONAL_GLYPH_RE = re.compile(r"[→←➜➔»«›‹]")
_DIRECTIONAL_ICON_CLASS_RE = re.compile(r"(?:arrow|chevron|caret)[-_](?:left|right)", re.IGNORECASE)
_MEDIA_OR_VOID_TAGS = frozenset({"img", "svg", "video", "canvas", "hr", "br"})
_NON_TEXT_LAYOUT_HINTS = ("sidebar", "shell", "container", "wrapper", "avatar", "icon", "logo", "divider")
_TEXT_CONTAINER_HINTS = ("btn", "button", "pill", "badge", "card", "tab", "chip", "tag", "label", "cta")


@dataclass
class CSSDeclaration:
    """Single parsed CSS property/value declaration with source metadata."""

    selector: str
    css_rule_selector: str
    prop: str
    value: str
    origin: str  # "<style>" or "inline"
    line: Optional[int]
    sibling_props: dict[str, str]
    i18n_keys: list[str]
    tag_names: list[str]
    matched_texts: list[str]


def _format_single_tag(tag: Tag) -> str:
    """Build a concise CSS selector segment for one BeautifulSoup Tag."""
    parts = [tag.name]
    tag_id = tag.get("id")
    if isinstance(tag_id, str) and tag_id.strip():
        parts.append(f"#{tag_id.strip()}")
    classes = tag.get("class")
    if isinstance(classes, list) and classes:
        parts.append("." + ".".join(str(c) for c in classes[:3]))
    data_key = tag.get("data-i18n")
    if isinstance(data_key, str) and data_key.strip():
        parts.append(f'[data-i18n="{data_key.strip()}"]')
    return "".join(parts)


def build_hierarchical_selector(tag: Tag) -> str:
    """Build an exact hierarchical DOM selector path (e.g. 'div.sidebar > nav.menu > a.nav-link')."""
    if tag.name in {"html", "body", "head"}:
        return _format_single_tag(tag)

    chain: list[str] = []
    cur: Optional[Tag] = tag
    while cur is not None and isinstance(cur, Tag):
        if cur.name in {"html", "body", "[document]"}:
            break
        chain.append(_format_single_tag(cur))
        cur = cur.parent if isinstance(cur.parent, Tag) else None

    chain.reverse()
    return " > ".join(chain) if chain else _format_single_tag(tag)


def _strip_css_comments_preserve_lines(css_text: str) -> str:
    """Replace CSS /* ... */ comments with spaces/newlines so line offsets stay exact."""
    def _replacer(match: re.Match[str]) -> str:
        return "\n" * match.group(0).count("\n")

    return re.sub(r"/\*.*?\*/", _replacer, css_text, flags=re.DOTALL)


def _parse_style_declarations(decl_block: str, base_line: Optional[int]) -> list[tuple[str, str, Optional[int]]]:
    """Parse declarations inside `{ ... }` while tracking relative line offsets."""
    results: list[tuple[str, str, Optional[int]]] = []
    pos = 0
    for chunk in decl_block.split(";"):
        stripped = chunk.strip()
        if ":" in stripped:
            prop, val = stripped.split(":", 1)
            prop_clean = prop.strip().lower()
            val_clean = val.strip()
            if prop_clean and val_clean:
                leading_ws = len(chunk) - len(chunk.lstrip())
                line_offset = decl_block[: pos + leading_ws].count("\n")
                line_no = (base_line + line_offset) if base_line is not None else None
                results.append((prop_clean, val_clean, line_no))
        pos += len(chunk) + 1
    return results


def _parse_stylesheet_blocks(css_text: str, style_start_line: Optional[int]) -> list[tuple[str, list[tuple[str, str, Optional[int]]]]]:
    """Extract (selector, declarations) blocks from a <style> block, handling nested @-rules."""
    cleaned = _strip_css_comments_preserve_lines(css_text)
    blocks: list[tuple[str, list[tuple[str, str, Optional[int]]]]] = []

    def _scan(text: str, offset_line: int) -> None:
        i = 0
        n = len(text)
        while i < n:
            open_idx = text.find("{", i)
            if open_idx == -1:
                break
            header = text[i:open_idx].strip()
            depth = 1
            j = open_idx + 1
            while j < n and depth > 0:
                if text[j] == "{":
                    depth += 1
                elif text[j] == "}":
                    depth -= 1
                j += 1
            body = text[open_idx + 1 : j - 1] if depth == 0 else text[open_idx + 1 :]
            if header.startswith("@"):
                inner_offset = offset_line + text[: open_idx + 1].count("\n")
                _scan(body, inner_offset)
            elif header:
                block_start_line = (
                    (style_start_line or 1) + offset_line + text[: open_idx + 1].count("\n")
                )
                decls = _parse_style_declarations(body, block_start_line)
                if decls:
                    blocks.append((header, decls))
            i = j

    _scan(cleaned, 0)
    return blocks


def _resolve_selector_elements(soup: BeautifulSoup, selector: str) -> list[Tag]:
    """Safely resolve elements matching a CSS selector (stripping pseudo-classes)."""
    matched: list[Tag] = []
    for sub in selector.split(","):
        clean_sub = re.sub(r"::?[A-Za-z0-9_-]+(?:\([^)]*\))?", "", sub).strip()
        if not clean_sub:
            continue
        try:
            matched.extend(el for el in soup.select(clean_sub) if isinstance(el, Tag))
        except Exception:
            continue
    return matched


def _extract_css_declarations(soup: BeautifulSoup) -> list[CSSDeclaration]:
    """Collect CSS declarations from <style> tags and inline style attributes."""
    collected: list[CSSDeclaration] = []

    for style_tag in soup.find_all("style"):
        css_text = style_tag.string or "".join(style_tag.strings)
        if not css_text.strip():
            continue
        style_line = getattr(style_tag, "sourceline", None)
        for rule_selector, decls in _parse_stylesheet_blocks(css_text, style_line):
            sibling_map = {prop: val for prop, val, _ in decls}
            matched_tags = _resolve_selector_elements(soup, rule_selector)
            if matched_tags:
                dom_paths = [build_hierarchical_selector(t) for t in matched_tags[:2]]
                exact_selector = ", ".join(dict.fromkeys(dom_paths))
            else:
                exact_selector = rule_selector

            i18n_keys = [
                str(t.get("data-i18n"))
                for t in matched_tags
                if isinstance(t.get("data-i18n"), str) and str(t.get("data-i18n")).strip()
            ]
            if not i18n_keys:
                for t in matched_tags:
                    for child in t.find_all(attrs={"data-i18n": True}):
                        key_val = child.get("data-i18n")
                        if isinstance(key_val, str) and key_val.strip():
                            i18n_keys.append(key_val.strip())
            matched_texts = [
                " ".join(t.stripped_strings)
                for t in matched_tags
                if " ".join(t.stripped_strings)
            ]
            tag_names = [t.name for t in matched_tags]
            for prop, val, line_no in decls:
                collected.append(
                    CSSDeclaration(
                        selector=exact_selector,
                        css_rule_selector=rule_selector,
                        prop=prop,
                        value=val,
                        origin="<style>",
                        line=line_no,
                        sibling_props=sibling_map,
                        i18n_keys=list(dict.fromkeys(i18n_keys)),
                        tag_names=tag_names,
                        matched_texts=matched_texts,
                    )
                )

    for tag in soup.find_all(style=True):
        inline_css = tag.get("style")
        if not isinstance(inline_css, str) or not inline_css.strip():
            continue
        tag_line = getattr(tag, "sourceline", None)
        decls = _parse_style_declarations(inline_css, tag_line)
        sibling_map = {prop: val for prop, val, _ in decls}
        i18n_key = tag.get("data-i18n")
        keys = [i18n_key.strip()] if isinstance(i18n_key, str) and i18n_key.strip() else []
        selector = build_hierarchical_selector(tag)
        tag_text = " ".join(tag.stripped_strings)
        for prop, val, line_no in decls:
            collected.append(
                CSSDeclaration(
                    selector=selector,
                    css_rule_selector=selector,
                    prop=prop,
                    value=val,
                    origin="inline",
                    line=line_no,
                    sibling_props=sibling_map,
                    i18n_keys=keys,
                    tag_names=[tag.name],
                    matched_texts=[tag_text] if tag_text else [],
                )
            )

    return collected


def _has_rtl_ancestor(tag: Tag) -> bool:
    """Return True if an element or any ancestor declares dir='rtl'."""
    cur: Optional[Tag] = tag
    while cur is not None and isinstance(cur, Tag):
        dir_val = cur.get("dir")
        if isinstance(dir_val, str) and dir_val.strip().lower() == "rtl":
            return True
        if isinstance(dir_val, str) and dir_val.strip().lower() == "ltr":
            return False
        cur = cur.parent if isinstance(cur.parent, Tag) else None
    return False


def _has_bdi_ancestor(tag: Tag) -> bool:
    """Return True if tag itself or an ancestor isolates bidi text (<bdi>, <code>, <pre>)."""
    cur: Optional[Tag] = tag
    while cur is not None and isinstance(cur, Tag):
        if cur.name in {"bdi", "code", "pre"}:
            return True
        cur = cur.parent if isinstance(cur.parent, Tag) else None
    return False


_STRUCTURAL_TAG_NAMES = frozenset(
    {
        "html",
        "head",
        "body",
        "div",
        "main",
        "section",
        "header",
        "footer",
        "nav",
        "aside",
        "form",
        "button",
        "p",
        "ul",
        "ol",
        "table",
    }
)


def _detect_malformed_html_structure(html_text: str) -> list[dict[str, Any]]:
    """Detect unclosed <style>/<script>, truncated '<tag' openers, and unbalanced container tags."""
    issues: list[dict[str, Any]] = []
    # Strip comments first so comment text isn't misread as tags
    no_comments = re.sub(r"<!--.*?-->", "", html_text, flags=re.DOTALL)

    for raw_tag in ("style", "script"):
        opens = len(re.findall(rf"<{raw_tag}\b[^>]*>", no_comments, flags=re.IGNORECASE))
        closes = len(re.findall(rf"</{raw_tag}\s*>", no_comments, flags=re.IGNORECASE))
        if opens > closes:
            issues.append(
                {
                    "selector": raw_tag,
                    "severity": Severity.HIGH,
                    "detail": f"Unclosed <{raw_tag}> block ({opens} opened, {closes} closed).",
                }
            )

    # Remove valid style/script blocks before scanning HTML tags
    cleaned = re.sub(r"<(style|script)\b[^>]*>.*?</\1\s*>", "", no_comments, flags=re.DOTALL | re.IGNORECASE)

    # Detect truncated '<tag ...' without closing '>'
    if re.search(r"<[A-Za-z][^>]*$", cleaned):
        issues.append(
            {
                "selector": "document",
                "severity": Severity.HIGH,
                "detail": "Truncated HTML tag missing closing '>' before end of file.",
            }
        )

    stack: list[tuple[str, int]] = []
    tag_re = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9]*)\b([^>]*)>")
    for m in tag_re.finditer(cleaned):
        is_close = m.group(1) == "/"
        name = m.group(2).lower()
        attrs = m.group(3)
        if name not in _STRUCTURAL_TAG_NAMES or attrs.rstrip().endswith("/"):
            continue
        line_no = cleaned[: m.start()].count("\n") + 1
        if not is_close:
            stack.append((name, line_no))
        else:
            if stack and stack[-1][0] == name:
                stack.pop()
            elif any(item[0] == name for item in stack):
                while stack and stack[-1][0] != name:
                    unclosed_name, unclosed_line = stack.pop()
                    issues.append(
                        {
                            "selector": unclosed_name,
                            "line": unclosed_line,
                            "severity": Severity.MEDIUM,
                            "detail": f"Unclosed <{unclosed_name}> tag opened at line {unclosed_line} before </{name}>.",
                        }
                    )
                if stack and stack[-1][0] == name:
                    stack.pop()
            else:
                issues.append(
                    {
                        "selector": name,
                        "line": line_no,
                        "severity": Severity.MEDIUM,
                        "detail": f"Unexpected closing </{name}> tag at line {line_no} with no matching opener.",
                    }
                )

    for unclosed_name, unclosed_line in stack:
        issues.append(
            {
                "selector": unclosed_name,
                "line": unclosed_line,
                "severity": Severity.MEDIUM,
                "detail": f"Unclosed <{unclosed_name}> tag opened at line {unclosed_line}.",
            }
        )
    return issues


def _is_asymmetric_horizontal_shorthand(value: str) -> Optional[tuple[str, str]]:
    """For 4-value margin/padding shorthands, return (right, left) if right != left."""
    clean = re.sub(r"\s*!important\s*$", "", value.strip(), flags=re.IGNORECASE)
    parts = clean.split()
    if len(parts) == 4 and parts[1].lower() != parts[3].lower():
        return parts[1], parts[3]
    return None


def _build_css_patch_snippet(decl: CSSDeclaration, replacement_decl: str) -> dict[str, str]:
    """Build a copy-pasteable before/after CSS patch snippet."""
    before_decl = f"{decl.prop}: {decl.value};"
    if decl.origin == "<style>":
        before = f"{decl.css_rule_selector} {{ {before_decl} }}"
        after = f"{decl.css_rule_selector} {{ {replacement_decl} }}"
    else:
        before = f'style="... {before_decl} ..."'
        after = f'style="... {replacement_decl} ..."'
    return {
        "before": before,
        "after": after,
        "target_selector": decl.css_rule_selector,
    }


def analyze_templates(
    template_files: list[Path],
    *,
    root_dir: Optional[Path] = None,
    baseline_locale: Optional[ParsedLocale] = None,
    target_locales: Optional[list[ParsedLocale]] = None,
    expansion_threshold: float = 0.40,
    start_defect_index: int = 1,
) -> tuple[list[Defect], list[TemplateSummary], int]:
    """Run deterministic rules R06-R09 across all HTML templates."""
    defects: list[Defect] = []
    summaries: list[TemplateSummary] = []
    next_id = start_defect_index
    targets = target_locales or []

    def add_defect(**kwargs: Any) -> None:
        nonlocal next_id
        defect_id = f"DEF-{next_id:04d}"
        next_id += 1
        defects.append(make_defect(defect_id=defect_id, **kwargs))

    for html_path in template_files:
        display_path = (
            html_path.relative_to(root_dir).as_posix()
            if root_dir and html_path.is_relative_to(root_dir)
            else html_path.as_posix()
        )
        html_text = html_path.read_text(encoding="utf-8-sig")
        tmpl_defect_start = len(defects)

        if not html_text.strip():
            add_defect(
                rule_id="R06",
                severity=Severity.CRITICAL,
                message=f"Template file '{display_path}' is empty (0 bytes).",
                location=DefectLocation(file=display_path, selector="document", line=1),
                actual_value="",
                metrics={"issue": "empty_html_file"},
            )
            summaries.append(
                TemplateSummary(
                    file=display_path,
                    declared_lang=None,
                    declared_dir=None,
                    i18n_keys_referenced=[],
                    defect_count=1,
                    defects_by_rule={"R06": 1},
                )
            )
            continue

        for struct_issue in _detect_malformed_html_structure(html_text):
            add_defect(
                rule_id="R08",
                severity=struct_issue["severity"],
                message=f"Malformed HTML structure in '{display_path}': {struct_issue['detail']}",
                location=DefectLocation(
                    file=display_path,
                    selector=struct_issue["selector"],
                    line=struct_issue.get("line") or 1,
                ),
                metrics={"issue": "malformed_html", "detail": struct_issue["detail"]},
                suggested_fix="Fix unbalanced or unclosed HTML/<style> tags so DOM and CSS parse reliably.",
            )

        try:
            soup = BeautifulSoup(html_text, "html.parser")
        except Exception as exc:
            add_defect(
                rule_id="R06",
                severity=Severity.CRITICAL,
                message=f"HTML parser failed cleanly on '{display_path}': {exc}",
                location=DefectLocation(file=display_path, selector="document", line=1),
                metrics={"issue": "html_parse_error", "error": str(exc)},
            )
            summaries.append(
                TemplateSummary(
                    file=display_path,
                    declared_lang=None,
                    declared_dir=None,
                    i18n_keys_referenced=[],
                    defect_count=len(defects) - tmpl_defect_start,
                    defects_by_rule={"R06": 1},
                )
            )
            continue

        html_tag = soup.find("html")
        declared_lang: Optional[str] = None
        declared_dir: Optional[str] = None

        # R06: Root document lang & dir compliance
        if not isinstance(html_tag, Tag):
            add_defect(
                rule_id="R06",
                severity=Severity.CRITICAL,
                message="Document is missing a root <html> element with lang and dir attributes.",
                location=DefectLocation(file=display_path, selector="html", line=1),
                actual_value=None,
                metrics={
                    "missing": ["html", "lang", "dir"],
                    "rtl_css_patch": {
                        "before": "(missing <html> root)",
                        "after": '<html lang="ur" dir="rtl">',
                    },
                },
            )
        else:
            html_line = getattr(html_tag, "sourceline", 1)
            raw_lang = html_tag.get("lang")
            raw_dir = html_tag.get("dir")
            declared_lang = raw_lang.strip() if isinstance(raw_lang, str) and raw_lang.strip() else None
            declared_dir = raw_dir.strip().lower() if isinstance(raw_dir, str) and raw_dir.strip() else None
            open_tag = str(html_tag)[:120].split(">")[0] + ">"

            if not declared_lang:
                add_defect(
                    rule_id="R06",
                    severity=Severity.CRITICAL,
                    message="Root <html> element is missing a 'lang' attribute (required for localization, font shaping, and screen readers).",
                    location=DefectLocation(file=display_path, selector="html", line=html_line),
                    actual_value=open_tag,
                    metrics={
                        "missing_attribute": "lang",
                        "rtl_css_patch": {
                            "before": open_tag,
                            "after": '<html lang="{{locale}}" dir="{{dir}}">',
                        },
                    },
                )

            if not declared_dir:
                add_defect(
                    rule_id="R06",
                    severity=Severity.CRITICAL,
                    message="Root <html> element is missing a 'dir' attribute (RTL layouts require dir=\"rtl\").",
                    location=DefectLocation(file=display_path, selector="html", line=html_line),
                    actual_value=open_tag,
                    metrics={
                        "missing_attribute": "dir",
                        "rtl_css_patch": {
                            "before": open_tag,
                            "after": f'<html lang="{declared_lang or "{{locale}}"}" dir="rtl">',
                        },
                    },
                )
            elif declared_dir not in {"ltr", "rtl", "auto"} and not _DYNAMIC_TEMPLATE_RE.search(declared_dir):
                add_defect(
                    rule_id="R06",
                    severity=Severity.HIGH,
                    message=f"Root <html> element has invalid dir='{declared_dir}'; expected 'rtl', 'ltr', or 'auto'.",
                    location=DefectLocation(file=display_path, selector="html", line=html_line),
                    actual_value=declared_dir,
                    metrics={"invalid_attribute": "dir"},
                )
            elif declared_lang and not _DYNAMIC_TEMPLATE_RE.search(declared_lang):
                base_lang = normalize_base_lang(declared_lang)
                if base_lang in RTL_LOCALES and declared_dir != "rtl":
                    add_defect(
                        rule_id="R06",
                        severity=Severity.CRITICAL,
                        message=f"RTL language lang='{declared_lang}' requires dir=\"rtl\", found dir=\"{declared_dir}\".",
                        location=DefectLocation(file=display_path, selector="html", line=html_line),
                        actual_value=f'lang="{declared_lang}" dir="{declared_dir}"',
                        metrics={
                            "expected_dir": "rtl",
                            "actual_dir": declared_dir,
                            "rtl_css_patch": {
                                "before": open_tag,
                                "after": f'<html lang="{declared_lang}" dir="rtl">',
                            },
                        },
                    )
                elif base_lang not in RTL_LOCALES and declared_dir == "rtl":
                    add_defect(
                        rule_id="R06",
                        severity=Severity.HIGH,
                        message=f"LTR language lang='{declared_lang}' conflicts with dir=\"rtl\".",
                        location=DefectLocation(file=display_path, selector="html", line=html_line),
                        actual_value=f'lang="{declared_lang}" dir="{declared_dir}"',
                        metrics={
                            "expected_dir": "ltr",
                            "actual_dir": declared_dir,
                            "rtl_css_patch": {
                                "before": open_tag,
                                "after": f'<html lang="{declared_lang}" dir="ltr">',
                            },
                        },
                    )

        is_rtl_doc = declared_dir == "rtl" or (
            declared_lang is not None and normalize_base_lang(declared_lang) in RTL_LOCALES
        )

        css_decls = _extract_css_declarations(soup)
        seen_offset_pairs: set[tuple[str, str, Optional[int]]] = set()
        seen_overflow_rules: set[tuple[str, str]] = set()

        for decl in css_decls:
            loc = DefectLocation(
                file=display_path,
                locale=declared_lang,
                selector=decl.selector,
                line=decl.line,
            )

            # R07: Physical CSS properties
            if decl.prop in PHYSICAL_PROP_MAP:
                logical_prop = PHYSICAL_PROP_MAP[decl.prop]
                replacement = f"{logical_prop}: {decl.value};"
                patch = _build_css_patch_snippet(decl, replacement)
                add_defect(
                    rule_id="R07",
                    severity=Severity.HIGH,
                    message=(
                        f"Non-logical CSS property '{decl.prop}: {decl.value}' in {decl.origin} "
                        f"rule '{decl.selector}'; use '{logical_prop}' for RTL mirroring."
                    ),
                    location=loc,
                    actual_value=f"{decl.prop}: {decl.value}",
                    metrics={
                        "origin": decl.origin,
                        "css_rule_selector": decl.css_rule_selector,
                        "property": decl.prop,
                        "logical_equivalent": logical_prop,
                        "rtl_css_patch": patch,
                    },
                    suggested_fix=f"Replace `{patch['before']}` with `{patch['after']}`",
                )
            elif decl.prop == "text-align" and re.sub(r"\s*!important\s*$", "", decl.value, flags=re.IGNORECASE).strip().lower() in {"left", "right"}:
                val_clean = re.sub(r"\s*!important\s*$", "", decl.value, flags=re.IGNORECASE).strip().lower()
                logical_align = "start" if val_clean == "left" else "end"
                replacement = f"text-align: {logical_align};"
                patch = _build_css_patch_snippet(decl, replacement)
                add_defect(
                    rule_id="R07",
                    severity=Severity.HIGH,
                    message=(
                        f"Physical text alignment 'text-align: {decl.value}' in {decl.origin} "
                        f"rule '{decl.selector}'; use 'text-align: {logical_align}'."
                    ),
                    location=loc,
                    actual_value=f"text-align: {decl.value}",
                    metrics={
                        "origin": decl.origin,
                        "css_rule_selector": decl.css_rule_selector,
                        "property": "text-align",
                        "logical_equivalent": f"text-align: {logical_align}",
                        "rtl_css_patch": patch,
                    },
                    suggested_fix=f"Replace `{patch['before']}` with `{patch['after']}`",
                )
            elif decl.prop in {"margin", "padding"}:
                asym = _is_asymmetric_horizontal_shorthand(decl.value)
                if asym:
                    right_v, left_v = asym
                    parts = re.sub(r"\s*!important\s*$", "", decl.value.strip(), flags=re.IGNORECASE).split()
                    logical_repl = (
                        f"{decl.prop}-block: {parts[0]} {parts[2]}; "
                        f"{decl.prop}-inline: {left_v} {right_v};"
                    )
                    patch = _build_css_patch_snippet(decl, logical_repl)
                    add_defect(
                        rule_id="R07",
                        severity=Severity.MEDIUM,
                        message=(
                            f"Asymmetric 4-value shorthand '{decl.prop}: {decl.value}' in '{decl.selector}' "
                            f"(right={right_v}, left={left_v}) does not flip in RTL."
                        ),
                        location=loc,
                        actual_value=f"{decl.prop}: {decl.value}",
                        metrics={
                            "origin": decl.origin,
                            "css_rule_selector": decl.css_rule_selector,
                            "property": decl.prop,
                            "right": right_v,
                            "left": left_v,
                            "rtl_css_patch": patch,
                        },
                        suggested_fix=f"Replace `{patch['before']}` with `{patch['after']}`",
                    )

            # R08: Mixed LTR/RTL floats, clears, physical offsets, direction overrides
            clean_val = re.sub(r"\s*!important\s*$", "", decl.value, flags=re.IGNORECASE).strip().lower()
            if decl.prop in {"float", "clear"} and clean_val in PHYSICAL_FLOAT_CLEAR_MAP:
                logical_val = PHYSICAL_FLOAT_CLEAR_MAP[clean_val]
                replacement = f"{decl.prop}: {logical_val};"
                patch = _build_css_patch_snippet(decl, replacement)
                add_defect(
                    rule_id="R08",
                    severity=Severity.HIGH,
                    message=(
                        f"Physical '{decl.prop}: {decl.value}' in {decl.origin} rule '{decl.selector}' "
                        f"breaks RTL flow symmetry; prefer '{decl.prop}: {logical_val}' or Flex/Grid."
                    ),
                    location=loc,
                    actual_value=f"{decl.prop}: {decl.value}",
                    metrics={
                        "origin": decl.origin,
                        "css_rule_selector": decl.css_rule_selector,
                        "property": decl.prop,
                        "logical_equivalent": f"{decl.prop}: {logical_val}",
                        "rtl_css_patch": patch,
                    },
                    suggested_fix=f"Replace `{patch['before']}` with `{patch['after']}`",
                )
            elif decl.prop in PHYSICAL_OFFSET_MAP:
                left_val = decl.sibling_props.get("left", "").strip().lower()
                right_val = decl.sibling_props.get("right", "").strip().lower()
                if not (left_val in {"0", "0px"} and right_val in {"0", "0px"}):
                    pair_key = (decl.selector, decl.prop, decl.line)
                    if pair_key not in seen_offset_pairs:
                        seen_offset_pairs.add(pair_key)
                        logical_offset = PHYSICAL_OFFSET_MAP[decl.prop]
                        replacement = f"{logical_offset}: {decl.value};"
                        patch = _build_css_patch_snippet(decl, replacement)
                        add_defect(
                            rule_id="R08",
                            severity=Severity.HIGH,
                            message=(
                                f"Physical positioning '{decl.prop}: {decl.value}' in {decl.origin} "
                                f"rule '{decl.selector}' fails to mirror in RTL; use '{logical_offset}: {decl.value}'."
                            ),
                            location=loc,
                            actual_value=f"{decl.prop}: {decl.value}",
                            metrics={
                                "origin": decl.origin,
                                "css_rule_selector": decl.css_rule_selector,
                                "property": decl.prop,
                                "logical_equivalent": logical_offset,
                                "rtl_css_patch": patch,
                            },
                            suggested_fix=f"Replace `{patch['before']}` with `{patch['after']}`",
                        )
            elif decl.prop == "direction" and clean_val == "ltr" and is_rtl_doc:
                patch = _build_css_patch_snippet(decl, "direction: inherit; /* isolate LTR tokens via <bdi> */")
                add_defect(
                    rule_id="R08",
                    severity=Severity.HIGH,
                    message=(
                        f"Hardcoded CSS 'direction: ltr' in {decl.origin} rule '{decl.selector}' "
                        f"inside an RTL document creates mixed directional layout conflicts."
                    ),
                    location=loc,
                    actual_value=f"direction: {decl.value}",
                    metrics={
                        "origin": decl.origin,
                        "css_rule_selector": decl.css_rule_selector,
                        "property": "direction",
                        "rtl_css_patch": patch,
                    },
                    suggested_fix=f"Replace `{patch['before']}` with `{patch['after']}`",
                )

            # R09: Fixed-width UI container & text overflow risks
            rule_key = (decl.selector, decl.origin)
            if rule_key not in seen_overflow_rules and decl.prop in {"width", "max-width", "height"}:
                if decl.tag_names and all(t in _MEDIA_OR_VOID_TAGS for t in decl.tag_names):
                    continue

                px_match = _PX_RE.match(clean_val)
                if not px_match:
                    continue
                px_val = float(px_match.group(1))

                has_nowrap = decl.sibling_props.get("white-space", "").strip().lower() == "nowrap"
                has_clip = (
                    decl.sibling_props.get("overflow", "").strip().lower() == "hidden"
                    or decl.sibling_props.get("overflow-x", "").strip().lower() == "hidden"
                    or decl.sibling_props.get("text-overflow", "").strip().lower() == "ellipsis"
                )
                selector_lower = decl.selector.lower()
                looks_like_text_widget = any(h in selector_lower for h in _TEXT_CONTAINER_HINTS) or bool(decl.i18n_keys)
                looks_like_layout_chrome = any(h in selector_lower for h in _NON_TEXT_LAYOUT_HINTS)

                is_width_risk = (
                    decl.prop == "width"
                    and not looks_like_layout_chrome
                    and (has_nowrap or has_clip or (looks_like_text_widget and px_val <= 300))
                )
                is_max_width_clip = decl.prop == "max-width" and (has_nowrap or has_clip) and px_val <= 300
                is_height_clip = decl.prop == "height" and has_clip and looks_like_text_widget and px_val <= 180

                if is_width_risk or is_max_width_clip or is_height_clip:
                    seen_overflow_rules.add(rule_key)
                    cross_locale = _correlate_overflow_keys(
                        i18n_keys=decl.i18n_keys,
                        container_width_px=px_val if decl.prop in {"width", "max-width"} else None,
                        baseline_locale=baseline_locale,
                        target_locales=targets,
                        expansion_threshold=expansion_threshold,
                    )
                    detail_suffix = ""
                    if cross_locale.get("worst_expansion"):
                        worst = cross_locale["worst_expansion"]
                        detail_suffix = (
                            f" Correlated key '{worst['key']}' expands +{worst['expansion_pct']}% "
                            f"in '{worst['locale']}' ('{worst['target_text']}')."
                        )

                    repl = (
                        f"min-width: {decl.value}; width: auto; max-width: 100%; "
                        f"padding-inline: 16px; white-space: normal; overflow-wrap: anywhere;"
                    )
                    patch = _build_css_patch_snippet(decl, repl)
                    add_defect(
                        rule_id="R09",
                        severity=Severity.HIGH,
                        message=(
                            f"Rigid container constraint '{decl.prop}: {decl.value}' on '{decl.selector}' "
                            f"({decl.origin}) risks truncating expanded localized strings.{detail_suffix}"
                        ),
                        location=loc,
                        actual_value=f"{decl.prop}: {decl.value}",
                        metrics={
                            "origin": decl.origin,
                            "css_rule_selector": decl.css_rule_selector,
                            "constraint": f"{decl.prop}: {decl.value}",
                            "white_space_nowrap": has_nowrap,
                            "overflow_hidden": has_clip,
                            "linked_i18n_keys": decl.i18n_keys,
                            "rtl_css_patch": patch,
                            **cross_locale,
                        },
                        suggested_fix=f"Replace `{patch['before']}` with `{patch['after']}`",
                    )

        # R08 DOM-level checks on RTL templates
        if is_rtl_doc:
            _check_rtl_dom_elements(soup, display_path, declared_lang, add_defect)

        referenced_keys = sorted(
            {
                str(tag.get("data-i18n")).strip()
                for tag in soup.find_all(attrs={"data-i18n": True})
                if isinstance(tag.get("data-i18n"), str) and str(tag.get("data-i18n")).strip()
            }
        )
        tmpl_defects = defects[tmpl_defect_start:]
        by_rule: dict[str, int] = {}
        for d in tmpl_defects:
            by_rule[d.rule_id] = by_rule.get(d.rule_id, 0) + 1

        summaries.append(
            TemplateSummary(
                file=display_path,
                declared_lang=declared_lang,
                declared_dir=declared_dir,
                i18n_keys_referenced=referenced_keys,
                defect_count=len(tmpl_defects),
                defects_by_rule=dict(sorted(by_rule.items())),
            )
        )

    return defects, summaries, next_id


def _correlate_overflow_keys(
    *,
    i18n_keys: list[str],
    container_width_px: Optional[float],
    baseline_locale: Optional[ParsedLocale],
    target_locales: list[ParsedLocale],
    expansion_threshold: float,
) -> dict[str, Any]:
    """Cross-reference DOM data-i18n keys against localized text lengths."""
    if not i18n_keys or not baseline_locale:
        return {}

    matches: list[dict[str, Any]] = []
    worst: Optional[dict[str, Any]] = None

    for key in i18n_keys:
        base_text = baseline_locale.get_text(key)
        if not base_text:
            continue
        for tgt in target_locales:
            tgt_text = tgt.get_text(key)
            if not tgt_text:
                continue
            ratio = (len(tgt_text) - len(base_text)) / max(len(base_text), 1)
            est_px = round(len(tgt_text) * 8.0 + 24.0, 1)
            if ratio > expansion_threshold or (container_width_px is not None and est_px > container_width_px):
                entry = {
                    "key": key,
                    "locale": tgt.locale,
                    "baseline_text": base_text,
                    "target_text": tgt_text,
                    "expansion_pct": round(ratio * 100.0, 1),
                    "estimated_rendered_px": est_px,
                    "container_width_px": container_width_px,
                }
                matches.append(entry)
                if worst is None or entry["expansion_pct"] > worst["expansion_pct"]:
                    worst = entry

    if not matches:
        return {}
    return {"overflow_correlations": matches, "worst_expansion": worst}


def _check_rtl_dom_elements(
    soup: BeautifulSoup,
    display_path: str,
    declared_lang: Optional[str],
    add_defect: Any,
) -> None:
    """Detect inline dir='ltr' conflicts, un-isolated bidi tokens (emails/numbers), and directional arrows."""
    body = soup.find("body") or soup
    for tag in body.find_all(True):
        if tag.name in {"script", "style"}:
            continue
        tag_line = getattr(tag, "sourceline", None)
        selector = build_hierarchical_selector(tag)

        # Conflicting dir="ltr" inside RTL document
        dir_attr = tag.get("dir")
        if (
            isinstance(dir_attr, str)
            and dir_attr.strip().lower() == "ltr"
            and tag.name not in {"bdi", "code", "pre"}
        ):
            add_defect(
                rule_id="R08",
                severity=Severity.HIGH,
                message=f"Element '{selector}' uses hardcoded dir=\"ltr\" inside an RTL template; prefer <bdi> for inline isolation.",
                location=DefectLocation(file=display_path, locale=declared_lang, selector=selector, line=tag_line),
                actual_value=f'<{tag.name} dir="ltr">',
                metrics={"issue": "hardcoded_ltr_in_rtl"},
            )

        # Un-mirrored directional icon classes
        classes = tag.get("class")
        if isinstance(classes, list):
            for cls in classes:
                if _DIRECTIONAL_ICON_CLASS_RE.search(str(cls)):
                    add_defect(
                        rule_id="R08",
                        severity=Severity.MEDIUM,
                        message=f"Directional icon class '{cls}' on '{selector}' in RTL context needs RTL mirroring.",
                        location=DefectLocation(file=display_path, locale=declared_lang, selector=selector, line=tag_line),
                        actual_value=str(cls),
                        metrics={"issue": "unmirrored_directional_icon"},
                    )

        # Direct text node checks
        direct_texts = [str(s) for s in tag.find_all(string=True, recursive=False)]
        joined_direct = " ".join(direct_texts).strip()
        if not joined_direct:
            continue

        if _DIRECTIONAL_GLYPH_RE.search(joined_direct) and _has_rtl_ancestor(tag):
            glyphs = "".join(sorted(set(_DIRECTIONAL_GLYPH_RE.findall(joined_direct))))
            add_defect(
                rule_id="R08",
                severity=Severity.MEDIUM,
                message=(
                    f"Un-mirrored directional glyph(s) '{glyphs}' inside RTL element '{selector}'; "
                    f"use logical icons or CSS RTL mirroring."
                ),
                location=DefectLocation(file=display_path, locale=declared_lang, selector=selector, line=tag_line),
                actual_value=joined_direct[:100],
                metrics={"issue": "unmirrored_directional_glyph", "glyphs": glyphs},
            )

        # Embedded LTR tokens (emails, phones, URLs, currency, IDs, multi-digit numbers) without <bdi>
        if not _has_bdi_ancestor(tag) and tag.name != "a" and _has_rtl_ancestor(tag):
            if not (isinstance(dir_attr, str) and dir_attr.strip().lower() == "ltr"):
                stripped_vars = _TEMPLATE_VAR_RE.sub(" ", joined_direct)
                bidi_tokens = _BIDI_EMBEDDED_LTR_RE.findall(stripped_vars)
                if bidi_tokens:
                    unique_tokens = list(dict.fromkeys(t.strip() for t in bidi_tokens if t.strip()))
                    add_defect(
                        rule_id="R08",
                        severity=Severity.MEDIUM,
                        message=(
                            f"Embedded LTR data ({', '.join(unique_tokens[:3])}) inside RTL element '{selector}' "
                            f"lacks <bdi> isolation, risking character reordering."
                        ),
                        location=DefectLocation(file=display_path, locale=declared_lang, selector=selector, line=tag_line),
                        actual_value=joined_direct[:120],
                        metrics={"issue": "unisolated_bidi_tokens", "tokens": unique_tokens},
                    )
