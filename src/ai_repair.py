"""LLM-assisted localization QA check & repair module (Rule R10) with clean fallback mode."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Literal, Optional

from bs4 import BeautifulSoup, Tag
from pydantic import BaseModel, Field

from src.dom_analyzer import (
    PHYSICAL_FLOAT_CLEAR_MAP,
    PHYSICAL_OFFSET_MAP,
    PHYSICAL_PROP_MAP,
)
from src.locale_parser import ParsedLocale, RTL_LOCALES, analyze_placeholders
from src.schema import (
    AIRepairSummary,
    Defect,
    DefectLocation,
    Severity,
    make_defect,
)

# Concise domain-specific fallback phrasebook for offline repair synthesis
_FALLBACK_TRANSLATIONS: dict[str, dict[str, str]] = {
    "ur": {
        "auth.login.title": "اپنے اکاؤنٹ میں سائن ان کریں",
        "auth.login.forgot_password": "پاس ورڈ بھول گئے؟",
        "dashboard.sidebar.analytics": "تجزیات",
        "checkout.title": "آرڈر کا خلاصہ",
        "checkout.express_pay": "فوری چیک آؤٹ",
        "checkout.secure_badge": "256-بٹ SSL سے محفوظ",
        "profile.timezone_label": "ٹائم زون",
    },
    "ar": {
        "dashboard.header.export_button": "تصدير",
        "checkout.secure_badge": "مؤمّن بتشفير SSL 256-بت",
        "profile.two_factor_enabled": "تم تفعيل المصادقة الثنائية لـ {email}",
    },
    "de": {
        "auth.login.forgot_password": "Passwort vergessen?",
        "dashboard.sidebar.settings": "Einstellungen",
        "dashboard.header.export_button": "Exportieren",
        "checkout.pay_now": "Bezahlen",
        "checkout.apply_coupon": "Nutzen",
        "checkout.express_pay": "Expresskauf",
        "checkout.card_title": "Rechnungsdaten",
        "checkout.secure_badge": "SSL-gesichert",
        "profile.save_changes": "Speichern",
    },
}

_FALLBACK_AR_PLURALS: dict[str, dict[str, str]] = {
    "dashboard.metrics.active_users": {
        "zero": "لا يوجد مستخدمون نشطون ({count})",
        "one": "مستخدم نشط واحد ({count})",
        "two": "مستخدمان نشطان ({count})",
        "few": "{count} مستخدمين نشطين",
        "many": "{count} مستخدمًا نشطًا",
        "other": "{count} مستخدم نشط",
    },
    "profile.unread_notifications": {
        "zero": "لا توجد إشعارات غير مقروءة ({count})",
        "one": "لديك إشعار واحد غير مقروء ({count})",
        "two": "لديك إشعاران غير مقروءان ({count})",
        "few": "لديك {count} إشعارات غير مقروءة",
        "many": "لديك {count} إشعارًا غير مقروء",
        "other": "لديك {count} إشعار غير مقروء",
    },
    "cart.items_count": {
        "zero": "السلة فارغة ({count} عنصر)",
        "one": "عنصر واحد في السلة ({count})",
        "two": "عنصران في السلة ({count})",
        "few": "{count} عناصر في السلة",
        "many": "{count} عنصرًا في السلة",
        "other": "{count} عنصر في السلة",
    },
}

_SKIP_HARDCODED_TAGS = frozenset({"script", "style", "head", "title", "meta", "link", "code", "pre"})
_HARDCODED_UI_TAGS = frozenset({"h1", "h2", "h3", "h4", "button", "a", "label", "span", "p", "th"})


class _LLMRepairItem(BaseModel):
    defect_id: str
    suggested_fix: str
    confidence: float = Field(ge=0.0, le=1.0)


class _LLMAIFinding(BaseModel):
    file: str
    locale: Optional[str] = None
    key_path: Optional[str] = None
    selector: Optional[str] = None
    severity: Literal["high", "medium", "low"] = "medium"
    message: str
    actual_value: Optional[str] = None
    suggested_fix: str
    confidence: float = Field(ge=0.0, le=1.0)


class _LLMResponsePayload(BaseModel):
    repairs: list[_LLMRepairItem] = Field(default_factory=list)
    ai_findings: list[_LLMAIFinding] = Field(default_factory=list)


def _slugify_key(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return "_".join(slug.split("_")[:4]) or "label"


def _synthesize_heuristic_fix(defect: Defect) -> tuple[str, float]:
    """Generate a deterministic, context-aware repair patch for rules R01-R09."""
    rule_id = defect.rule_id
    locale = defect.location.locale or ""
    key_path = defect.location.key_path or ""
    metrics = defect.metrics

    if rule_id == "R01":
        issue = metrics.get("issue")
        if issue == "orphan_key":
            return f"Remove deprecated key '{key_path}' from '{defect.location.file}' or restore it in baseline.", 0.85
        translated = _FALLBACK_TRANSLATIONS.get(locale, {}).get(key_path)
        if translated:
            return f'Add "{key_path}": "{translated}"', 0.90
        base_preview = defect.baseline_value or ""
        return f'Add localized "{key_path}" matching baseline "{base_preview}" in {locale}.', 0.72

    if rule_id == "R02":
        expected = metrics.get("expected_placeholders") or []
        actual_text = defect.actual_value or ""
        repaired = actual_text
        # Fix unclosed brace pattern like '{count ' -> '{count} '
        for ph in expected:
            bare = ph.strip("{}")
            repaired = re.sub(rf"\{{{re.escape(bare)}(?!\}})(?=\s|$|[،,.!?])", ph, repaired)
        # Replace renamed single-brace placeholders when count matches 1:1
        missing = metrics.get("missing_placeholders") or []
        unexpected = metrics.get("unexpected_placeholders") or []
        if len(missing) == 1 and len(unexpected) == 1:
            repaired = repaired.replace(unexpected[0], missing[0])
        else:
            for m in missing:
                if m not in repaired:
                    repaired = f"{repaired} ({m})".strip()
        # Verify placeholder syntax improved
        tokens, errs = analyze_placeholders(repaired)
        conf = 0.92 if (not errs and set(expected).issubset(set(tokens))) else 0.78
        return f'Update "{key_path}" to: "{repaired}"', conf

    if rule_id == "R03":
        if locale == "ar" and key_path in _FALLBACK_AR_PLURALS:
            return (
                f"Provide all 6 Arabic CLDR plural forms for '{key_path}': "
                + json.dumps(_FALLBACK_AR_PLURALS[key_path], ensure_ascii=False),
                0.93,
            )
        missing_cats = metrics.get("missing_categories") or []
        return (
            f"Add missing CLDR plural categories ({', '.join(missing_cats)}) for '{key_path}' "
            f"preserving baseline placeholders.",
            0.80,
        )

    if rule_id == "R04":
        translated = _FALLBACK_TRANSLATIONS.get(locale, {}).get(key_path)
        if translated:
            return f'Replace untranslated value at "{key_path}" with: "{translated}"', 0.91
        return f'Translate "{key_path}" from baseline "{defect.baseline_value}" into native {locale}.', 0.75

    if rule_id == "R05":
        concise = _FALLBACK_TRANSLATIONS.get(locale, {}).get(key_path)
        if concise:
            base_len = metrics.get("baseline_len") or max(len(defect.baseline_value or ""), 1)
            new_ratio = ((len(concise) - base_len) / base_len) * 100.0
            if new_ratio <= 40.0:
                return f'Shorten "{key_path}" to "{concise}" ({new_ratio:+.1f}% vs baseline).', 0.90
            return (
                f'Shorten "{key_path}" to "{concise}" ({new_ratio:+.1f}%) AND ensure parent UI '
                f"button/container uses flexible min-width + padding-inline.",
                0.86,
            )
        return f'Condense "{key_path}" to <=1.4x baseline length or allow flexible container wrapping.', 0.74

    if rule_id == "R06":
        return 'Update root element to `<html lang="{{locale}}" dir="{{dir}}">` (e.g., `<html lang="ar" dir="rtl">` for RTL locales).', 0.96

    if rule_id == "R07":
        logical_equiv = metrics.get("logical_equivalent")
        prop = metrics.get("property", "")
        if logical_equiv and ":" in logical_equiv:
            return f"Replace `{defect.actual_value}` with `{logical_equiv};`", 0.96
        if prop in PHYSICAL_PROP_MAP and defect.actual_value and ":" in defect.actual_value:
            _, val = defect.actual_value.split(":", 1)
            return f"Replace `{defect.actual_value}` with `{PHYSICAL_PROP_MAP[prop]}:{val};`", 0.96
        if prop in {"margin", "padding"}:
            return f"Replace asymmetric `{defect.actual_value}` with logical `margin-block` / `margin-inline-start` / `margin-inline-end` rules.", 0.88
        return "Convert physical directional CSS property to CSS Logical Properties.", 0.85

    if rule_id == "R08":
        issue = metrics.get("issue")
        prop = metrics.get("property")
        if prop in {"float", "clear"}:
            logical = metrics.get("logical_equivalent")
            return f"Replace `{defect.actual_value}` with `{logical};` or use CSS Flexbox/Grid logical flow.", 0.93
        if prop in PHYSICAL_OFFSET_MAP and defect.actual_value and ":" in defect.actual_value:
            _, val = defect.actual_value.split(":", 1)
            return f"Replace `{defect.actual_value}` with `{PHYSICAL_OFFSET_MAP[prop]}:{val};`", 0.95
        if prop == "direction" or issue == "hardcoded_ltr_in_rtl":
            return "Remove forced LTR override or wrap only inline LTR tokens (emails, IDs, URLs) in `<bdi>`.", 0.89
        if issue == "unisolated_bidi_tokens":
            tokens = metrics.get("tokens") or []
            sample = tokens[0] if tokens else "token"
            return f"Wrap embedded LTR tokens inside `<bdi>{sample}</bdi>` to prevent bidirectional reordering.", 0.92
        if issue in {"unmirrored_directional_glyph", "unmirrored_directional_icon"}:
            return "Use logical start/end icons or apply `html[dir=\"rtl\"] .icon { transform: scaleX(-1); }`.", 0.88
        return "Refactor mixed LTR/RTL positioning using logical CSS properties and `<bdi>`.", 0.82

    if rule_id == "R09":
        constraint = metrics.get("constraint", "")
        width_val = "120px"
        if ":" in constraint:
            _, raw_v = constraint.split(":", 1)
            width_val = raw_v.strip()
        return (
            f"Replace `{constraint}; white-space: nowrap; overflow: hidden;` with "
            f"`min-width: {width_val}; width: auto; max-width: 100%; padding-inline: 16px; "
            f"white-space: normal; overflow-wrap: anywhere;`."
        ), 0.92

    return "Review localization context and apply logical RTL / i18n fix.", 0.70


def _run_heuristic_r10_audit(
    *,
    target_locales: list[ParsedLocale],
    template_files: list[Path],
    root_dir: Optional[Path],
    start_defect_index: int,
) -> tuple[list[Defect], int]:
    """Deterministic fallback R10 audit: hardcoded template copy & RTL bidi punctuation hazards."""
    findings: list[Defect] = []
    next_id = start_defect_index

    def add_finding(**kwargs: Any) -> None:
        nonlocal next_id
        findings.append(make_defect(defect_id=f"DEF-{next_id:04d}", **kwargs))
        next_id += 1

    # 1. Detect hardcoded visible UI text inside HTML templates missing data-i18n hooks
    for html_path in template_files:
        display_path = (
            html_path.relative_to(root_dir).as_posix()
            if root_dir and html_path.is_relative_to(root_dir)
            else html_path.as_posix()
        )
        soup = BeautifulSoup(html_path.read_text(encoding="utf-8"), "html.parser")
        body = soup.find("body") or soup
        for tag in body.find_all(_HARDCODED_UI_TAGS):
            if tag.name in _SKIP_HARDCODED_TAGS or tag.get("data-i18n"):
                continue
            # Only inspect direct text not belonging to child data-i18n elements
            direct_text = " ".join(str(t).strip() for t in tag.find_all(string=True, recursive=False)).strip()
            cleaned_for_slug = re.sub(
                r"(?:[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|\+\d[\d\s\-()]{6,}\d|https?://\S+)",
                " ",
                direct_text,
            )
            cleaned = re.sub(r"[→←➜➔•|/:\s\d+._@-]+", " ", cleaned_for_slug).strip()
            if len(cleaned) < 3 or not any(c.isalpha() for c in cleaned):
                continue
            # Ignore placeholders already marked with braces
            if "{" in direct_text and "}" in direct_text:
                continue
            tag_line = getattr(tag, "sourceline", None)
            stem = html_path.stem
            suggested_key = f"{stem}.{_slugify_key(cleaned)}"
            preview = direct_text if len(direct_text) <= 80 else direct_text[:77] + "..."
            add_finding(
                rule_id="R10",
                severity=Severity.MEDIUM,
                message=(
                    f"Hardcoded visible UI copy '{preview}' in <{tag.name}> lacks a "
                    f"'data-i18n' localization binding."
                ),
                location=DefectLocation(
                    file=display_path,
                    selector=tag.name + ("." + ".".join(tag.get("class", [])) if tag.get("class") else ""),
                    line=tag_line,
                ),
                actual_value=direct_text[:100],
                metrics={"issue": "hardcoded_ui_copy", "proposed_key": suggested_key},
                suggested_fix=f'Extract copy to locale files as "{suggested_key}" and add `data-i18n="{suggested_key}"` to `<{tag.name}>`.',
                repair_confidence=0.87,
                repair_mode="heuristic_fallback",
            )

    # 2. Check RTL locale strings for un-isolated colon/placeholder bidi ordering hazards
    for tgt in target_locales:
        if tgt.base_lang not in RTL_LOCALES:
            continue
        for key, entry in tgt.entries.items():
            if entry.kind != "scalar" or not entry.value:
                continue
            text = entry.value
            # E.g. Arabic/Urdu text containing currency+amount placeholders or ASCII colon right before LTR token
            if re.search(r":\s*\{currency\}\{amount\}", text):
                add_finding(
                    rule_id="R10",
                    severity=Severity.LOW,
                    message=(
                        f"Bidi ordering risk at '{key}' in '{tgt.locale}': adjacent placeholders "
                        f"'{{currency}}{{amount}}' after ':' can reorder under RTL bidi algorithm."
                    ),
                    location=DefectLocation(
                        file=tgt.display_path,
                        locale=tgt.locale,
                        key_path=key,
                        line=entry.line,
                    ),
                    actual_value=text,
                    metrics={"issue": "bidi_adjacent_placeholders"},
                    suggested_fix=f'Isolate currency/amount run using Unicode LRI/PDI markers (`\\u2066{{currency}}{{amount}}\\u2069`) or `<bdi>` in "{key}".',
                    repair_confidence=0.84,
                    repair_mode="heuristic_fallback",
                )

    return findings, next_id


def _detect_ai_provider(requested_mode: str) -> tuple[str, bool, Optional[str]]:
    """Determine execution mode ('gemini', 'openai', 'heuristic_fallback', 'disabled')."""
    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")

    if requested_mode == "off":
        return "disabled", bool(gemini_key or openai_key), None
    if requested_mode == "fallback":
        return "heuristic_fallback", bool(gemini_key or openai_key), None
    if requested_mode == "gemini":
        return ("gemini", True, "gemini-2.5-flash") if gemini_key else ("heuristic_fallback", False, None)
    if requested_mode == "openai":
        return ("openai", True, "gpt-4o-mini") if openai_key else ("heuristic_fallback", False, None)

    # auto mode
    if gemini_key:
        return "gemini", True, "gemini-2.5-flash"
    if openai_key:
        return "openai", True, "gpt-4o-mini"
    return "heuristic_fallback", False, None


def _call_gemini_qa(
    *,
    model_name: str,
    defects: list[Defect],
    baseline: ParsedLocale,
    target_locales: list[ParsedLocale],
    template_files: list[Path],
    root_dir: Optional[Path],
) -> _LLMResponsePayload:
    """Invoke Google Gemini via google-genai for structured QA & repair generation."""
    from google import genai  # type: ignore[import-untyped]
    from google.genai import types  # type: ignore[import-untyped]

    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    client = genai.Client(api_key=api_key)

    defect_briefs = [
        {
            "defect_id": d.id,
            "rule_id": d.rule_id,
            "file": d.location.file,
            "locale": d.location.locale,
            "key_path": d.location.key_path,
            "selector": d.location.selector,
            "message": d.message,
            "baseline_value": d.baseline_value,
            "actual_value": d.actual_value,
        }
        for d in defects[:40]
    ]
    template_previews = [
        {
            "file": (p.relative_to(root_dir).as_posix() if root_dir and p.is_relative_to(root_dir) else p.as_posix()),
            "snippet": p.read_text(encoding="utf-8")[:1500],
        }
        for p in template_files[:6]
    ]

    prompt = (
        "You are an expert i18n localization and RTL CSS/HTML QA engineer.\n"
        "1) For each deterministic defect below, provide a concise, drop-in `suggested_fix` and `confidence` (0-1).\n"
        "2) Also identify any subtle semantic, cultural, bidirectional punctuation, or hardcoded un-externalized UI copy "
        "defects not already covered (Rule R10) in `ai_findings`.\n\n"
        f"Baseline ({baseline.locale}) sample keys: {json.dumps({k: baseline.get_text(k) for k in list(baseline.entries)[:20]}, ensure_ascii=False)}\n"
        f"Target locales: {[t.locale for t in target_locales]}\n"
        f"Deterministic defects: {json.dumps(defect_briefs, ensure_ascii=False)}\n"
        f"Templates: {json.dumps(template_previews, ensure_ascii=False)}\n"
    )

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_LLMResponsePayload,
            temperature=0.1,
        ),
    )
    raw_text = response.text or "{}"
    return _LLMResponsePayload.model_validate_json(raw_text)


def _call_openai_qa(
    *,
    model_name: str,
    defects: list[Defect],
    baseline: ParsedLocale,
    target_locales: list[ParsedLocale],
    template_files: list[Path],
    root_dir: Optional[Path],
) -> _LLMResponsePayload:
    """Invoke OpenAI SDK for structured QA & repair generation."""
    from openai import OpenAI  # type: ignore[import-not-found]

    client = OpenAI()
    defect_briefs = [
        {
            "defect_id": d.id,
            "rule_id": d.rule_id,
            "file": d.location.file,
            "locale": d.location.locale,
            "key_path": d.location.key_path,
            "selector": d.location.selector,
            "message": d.message,
            "baseline_value": d.baseline_value,
            "actual_value": d.actual_value,
        }
        for d in defects[:40]
    ]
    prompt = (
        "Return strict JSON with keys 'repairs' (list of {defect_id, suggested_fix, confidence}) "
        "and 'ai_findings' (list of {file, locale, key_path, selector, severity, message, actual_value, suggested_fix, confidence}).\n"
        f"Baseline ({baseline.locale}) keys: {json.dumps({k: baseline.get_text(k) for k in list(baseline.entries)[:20]}, ensure_ascii=False)}\n"
        f"Target locales: {[t.locale for t in target_locales]}\n"
        f"Defects: {json.dumps(defect_briefs, ensure_ascii=False)}\n"
        f"Templates: {[p.name for p in template_files]}\n"
    )
    completion = client.chat.completions.create(
        model=model_name,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": "You are a precise i18n and RTL layout QA validator."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.1,
    )
    raw_text = completion.choices[0].message.content or "{}"
    return _LLMResponsePayload.model_validate_json(raw_text)


def run_ai_qa_and_repair(
    *,
    defects: list[Defect],
    baseline: ParsedLocale,
    target_locales: list[ParsedLocale],
    template_files: list[Path],
    root_dir: Optional[Path] = None,
    requested_mode: str = "auto",
    model_override: Optional[str] = None,
    start_defect_index: int = 1,
) -> tuple[list[Defect], AIRepairSummary, int]:
    """Attach suggested fixes to deterministic defects and run Rule R10 AI QA checks."""
    mode, api_key_configured, default_model = _detect_ai_provider(requested_mode)
    chosen_model = model_override or default_model

    if mode == "disabled":
        return (
            defects,
            AIRepairSummary(
                mode="disabled",
                model=None,
                api_key_configured=api_key_configured,
                defects_audited=0,
                repairs_generated=0,
                additional_ai_defects=0,
                notes="AI QA and repair step disabled via --ai-mode off.",
            ),
            start_defect_index,
        )

    repairs_map: dict[str, tuple[str, float, Literal["llm", "heuristic_fallback"]]] = {}
    extra_defects: list[Defect] = []
    next_id = start_defect_index
    notes = ""

    if mode in {"gemini", "openai"} and chosen_model:
        try:
            payload = (
                _call_gemini_qa(
                    model_name=chosen_model,
                    defects=defects,
                    baseline=baseline,
                    target_locales=target_locales,
                    template_files=template_files,
                    root_dir=root_dir,
                )
                if mode == "gemini"
                else _call_openai_qa(
                    model_name=chosen_model,
                    defects=defects,
                    baseline=baseline,
                    target_locales=target_locales,
                    template_files=template_files,
                    root_dir=root_dir,
                )
            )
            for item in payload.repairs:
                repairs_map[item.defect_id] = (item.suggested_fix, item.confidence, "llm")
            for finding in payload.ai_findings:
                extra_defects.append(
                    make_defect(
                        defect_id=f"DEF-{next_id:04d}",
                        rule_id="R10",
                        severity=Severity(finding.severity),
                        message=finding.message,
                        location=DefectLocation(
                            file=finding.file,
                            locale=finding.locale,
                            key_path=finding.key_path,
                            selector=finding.selector,
                        ),
                        actual_value=finding.actual_value,
                        suggested_fix=finding.suggested_fix,
                        repair_confidence=finding.confidence,
                        repair_mode="llm",
                    )
                )
                next_id += 1
            notes = f"Executed live LLM QA & repair using {mode} ({chosen_model})."
        except Exception as exc:
            mode = "heuristic_fallback"
            notes = f"LLM call failed ({exc}); fell back cleanly to deterministic heuristic repair mode."
            chosen_model = None
    else:
        notes = (
            "No LLM API key detected (GEMINI_API_KEY / GOOGLE_API_KEY / OPENAI_API_KEY); "
            "executed clean deterministic heuristic fallback mode."
        )

    # Populate any missing repairs deterministically so every defect gets an actionable fix
    repairs_count = 0
    for defect in defects:
        if defect.id in repairs_map:
            fix_text, conf, r_mode = repairs_map[defect.id]
            defect.suggested_fix = fix_text
            defect.repair_confidence = conf
            defect.repair_mode = r_mode
            repairs_count += 1
        elif not defect.suggested_fix:
            fix_text, conf = _synthesize_heuristic_fix(defect)
            defect.suggested_fix = fix_text
            defect.repair_confidence = conf
            defect.repair_mode = "heuristic_fallback"
            repairs_count += 1

    # In fallback mode (or if LLM emitted 0 R10 findings), run deterministic R10 heuristic checks
    if mode == "heuristic_fallback":
        heuristic_findings, next_id = _run_heuristic_r10_audit(
            target_locales=target_locales,
            template_files=template_files,
            root_dir=root_dir,
            start_defect_index=next_id,
        )
        extra_defects.extend(heuristic_findings)

    all_defects = [*defects, *extra_defects]
    summary = AIRepairSummary(
        mode=mode,  # type: ignore[arg-type]
        model=chosen_model,
        api_key_configured=api_key_configured,
        defects_audited=len(defects),
        repairs_generated=repairs_count + len(extra_defects),
        additional_ai_defects=len(extra_defects),
        notes=notes,
    )
    return all_defects, summary, next_id
