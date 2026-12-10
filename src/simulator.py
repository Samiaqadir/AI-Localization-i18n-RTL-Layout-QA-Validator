"""Visual +35% German text-expansion and RTL (Urdu/Arabic) script rendering simulator."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Optional

from bs4 import BeautifulSoup, Tag

from src.dom_analyzer import (
    _BIDI_EMBEDDED_LTR_RE,
    _DIRECTIONAL_GLYPH_RE,
    _DIRECTIONAL_ICON_CLASS_RE,
    _MEDIA_OR_VOID_TAGS,
    _PX_RE,
    _TEMPLATE_VAR_RE,
    _extract_css_declarations,
    _has_bdi_ancestor,
    _has_rtl_ancestor,
    build_hierarchical_selector,
)
from src.locale_parser import ParsedLocale, RTL_LOCALES, normalize_base_lang
from src.schema import (
    Defect,
    DefectLocation,
    ExpansionSimulationCase,
    RTLSimulationCase,
    Severity,
    SimulationSummary,
    make_defect,
)

_CHAR_WIDTH_PX = 8.2
_CONTAINER_PADDING_PX = 24.0
_RTL_SCRIPT_WIDTH_MULTIPLIER = 1.15


def _find_element_text_and_key(soup: BeautifulSoup, selector: str) -> tuple[Optional[str], str]:
    """Resolve matching DOM element's i18n key and visible fallback text."""
    try:
        matches = soup.select(selector)
    except Exception:
        matches = []
    for tag in matches:
        if not isinstance(tag, Tag) or tag.name in _MEDIA_OR_VOID_TAGS:
            continue
        key = tag.get("data-i18n")
        if isinstance(key, str) and key.strip():
            return key.strip(), tag.get_text(" ", strip=True)
        child_i18n = tag.find(attrs={"data-i18n": True})
        if isinstance(child_i18n, Tag):
            ckey = child_i18n.get("data-i18n")
            if isinstance(ckey, str) and ckey.strip():
                return ckey.strip(), child_i18n.get_text(" ", strip=True)
        txt = tag.get_text(" ", strip=True)
        if txt:
            return None, txt
    return None, ""


def run_simulations(
    *,
    template_files: list[Path],
    root_dir: Optional[Path] = None,
    baseline_locale: Optional[ParsedLocale] = None,
    target_locales: Optional[list[ParsedLocale]] = None,
    existing_defects: Optional[list[Defect]] = None,
    expansion_factor: float = 0.35,
    rtl_locales: Optional[list[str]] = None,
    start_defect_index: int = 1,
) -> tuple[list[Defect], SimulationSummary, int]:
    """Run +35% German expansion simulation and Urdu/Arabic RTL script simulation."""
    targets = target_locales or []
    existing = existing_defects or []
    next_id = start_defect_index
    new_defects: list[Defect] = []

    def add_defect(**kwargs: Any) -> None:
        nonlocal next_id
        new_defects.append(make_defect(defect_id=f"DEF-{next_id:04d}", **kwargs))
        next_id += 1

    # Track existing defects to enrich rather than duplicate
    existing_r09_map: dict[tuple[str, str], Defect] = {
        (d.location.file, d.location.selector): d
        for d in existing
        if d.rule_id == "R09" and d.location.selector
    }
    existing_r06_missing_dir: set[str] = {
        d.location.file
        for d in existing
        if d.rule_id == "R06" and d.metrics.get("missing_attribute") == "dir"
    }

    de_locale = next((t for t in targets if t.base_lang == "de"), None)
    loaded_rtl = [t for t in targets if t.base_lang in RTL_LOCALES]
    rtl_codes_to_sim = (
        [t.locale for t in loaded_rtl]
        if loaded_rtl
        else (rtl_locales or ["ur", "ar"])
    )

    expansion_cases: list[ExpansionSimulationCase] = []
    rtl_cases: list[RTLSimulationCase] = []

    for html_path in template_files:
        display_path = (
            html_path.relative_to(root_dir).as_posix()
            if root_dir and html_path.is_relative_to(root_dir)
            else html_path.as_posix()
        )
        html_text = html_path.read_text(encoding="utf-8-sig")
        if not html_text.strip():
            continue
        try:
            soup = BeautifulSoup(html_text, "html.parser")
        except Exception:
            continue
        css_decls = _extract_css_declarations(soup)

        # --- 1. +35% German Expansion Simulation ---
        # Group CSS declarations by (selector, origin) to inspect constrained containers
        grouped_rules: dict[tuple[str, str], dict[str, Any]] = {}
        for decl in css_decls:
            if decl.tag_names and all(t in _MEDIA_OR_VOID_TAGS for t in decl.tag_names):
                continue
            g_key = (decl.selector, decl.origin)
            entry = grouped_rules.setdefault(
                g_key,
                {
                    "selector": decl.selector,
                    "css_rule_selector": decl.css_rule_selector,
                    "origin": decl.origin,
                    "line": decl.line,
                    "props": decl.sibling_props,
                    "i18n_keys": decl.i18n_keys,
                    "matched_texts": decl.matched_texts,
                },
            )
            if not entry["line"] and decl.line:
                entry["line"] = decl.line

        for g_entry in (grouped_rules.values() if expansion_factor > 0.0 else ()):
            props: dict[str, str] = g_entry["props"]
            raw_width = props.get("width", "")
            raw_max_width = props.get("max-width", "")
            has_nowrap = props.get("white-space", "").strip().lower() == "nowrap"
            has_overflow_hidden = (
                props.get("overflow", "").strip().lower() == "hidden"
                or props.get("overflow-x", "").strip().lower() == "hidden"
                or props.get("text-overflow", "").strip().lower() == "ellipsis"
            )

            w_match = _PX_RE.match(raw_width.strip()) if raw_width else None
            mw_match = _PX_RE.match(raw_max_width.strip()) if raw_max_width else None
            width_px = float(w_match.group(1)) if w_match else None
            max_width_px = float(mw_match.group(1)) if mw_match else None

            if width_px is None and max_width_px is None and not has_nowrap:
                continue

            i18n_key: Optional[str] = g_entry["i18n_keys"][0] if g_entry["i18n_keys"] else None
            fallback_text = g_entry["matched_texts"][0] if g_entry["matched_texts"] else ""
            if not i18n_key and not fallback_text:
                i18n_key, fallback_text = _find_element_text_and_key(soup, g_entry["selector"])

            baseline_text = (
                baseline_locale.get_text(i18n_key)
                if (baseline_locale and i18n_key)
                else None
            ) or fallback_text
            if not baseline_text:
                continue

            base_chars = len(baseline_text)
            sim_chars = math.ceil(base_chars * (1.0 + expansion_factor))
            sim_width_px = round(sim_chars * _CHAR_WIDTH_PX + _CONTAINER_PADDING_PX, 1)

            de_text = de_locale.get_text(i18n_key) if (de_locale and i18n_key) else None
            actual_chars = len(de_text) if de_text else None
            actual_width_px = (
                round(actual_chars * _CHAR_WIDTH_PX + _CONTAINER_PADDING_PX, 1)
                if actual_chars is not None
                else None
            )

            effective_limit = width_px if width_px is not None else max_width_px
            overflows_35 = bool(
                (effective_limit is not None and sim_width_px > effective_limit)
                or (has_nowrap and has_overflow_hidden and effective_limit is not None)
            )
            overflows_actual = bool(
                effective_limit is not None
                and actual_width_px is not None
                and actual_width_px > effective_limit
            )

            case = ExpansionSimulationCase(
                file=display_path,
                selector=g_entry["selector"],
                i18n_key=i18n_key,
                target_locale="de",
                baseline_text=baseline_text,
                baseline_chars=base_chars,
                simulated_chars_35pct=sim_chars,
                actual_target_chars=actual_chars,
                container_width_px=width_px,
                max_width_px=max_width_px,
                white_space_nowrap=has_nowrap,
                overflow_hidden=has_overflow_hidden,
                simulated_width_px=sim_width_px,
                actual_width_px=actual_width_px,
                overflows_at_35pct=overflows_35,
                overflows_actual=overflows_actual,
            )
            expansion_cases.append(case)

            if overflows_35 or overflows_actual:
                existing_def = existing_r09_map.get((display_path, g_entry["selector"]))
                sim_payload = {
                    "expansion_factor_pct": round(expansion_factor * 100.0, 1),
                    "baseline_chars": base_chars,
                    "simulated_chars_35pct": sim_chars,
                    "simulated_width_px": sim_width_px,
                    "container_limit_px": effective_limit,
                    "overflows_at_35pct": overflows_35,
                    "overflows_actual": overflows_actual,
                }
                if existing_def is not None:
                    existing_def.metrics["simulation_35pct"] = sim_payload
                else:
                    css_sel = g_entry["css_rule_selector"]
                    before_rule = (
                        f"{css_sel} {{ width: {width_px}px; }}"
                        if width_px
                        else f"{css_sel} {{ max-width: {max_width_px}px; }}"
                    )
                    after_rule = (
                        f"{css_sel} {{ min-width: {effective_limit:.0f}px; width: auto; "
                        f"max-width: 100%; white-space: normal; overflow-wrap: anywhere; }}"
                    )
                    add_defect(
                        rule_id="R09",
                        severity=Severity.HIGH,
                        message=(
                            f"[+35% Expansion Simulation] Container '{g_entry['selector']}' "
                            f"(limit {effective_limit}px) overflows under +{int(expansion_factor * 100)}% "
                            f"expansion ({base_chars} -> {sim_chars} chars, ~{sim_width_px}px)."
                        ),
                        location=DefectLocation(
                            file=display_path,
                            locale="de",
                            selector=g_entry["selector"],
                            line=g_entry["line"],
                        ),
                        baseline_value=baseline_text,
                        actual_value=de_text or f"~{sim_chars} chars ({sim_width_px}px)",
                        metrics={
                            "origin": g_entry["origin"],
                            "constraint": f"width_limit: {effective_limit}px",
                            "rtl_css_patch": {
                                "before": before_rule,
                                "after": after_rule,
                                "target_selector": css_sel,
                            },
                            "simulation_35pct": sim_payload,
                        },
                        suggested_fix=f"Replace `{before_rule}` with `{after_rule}`",
                    )

        # --- 2. RTL Script Rendering Simulation (ur / ar) ---
        html_tag = soup.find("html")
        declared_lang = (
            str(html_tag.get("lang")).strip()
            if isinstance(html_tag, Tag) and isinstance(html_tag.get("lang"), str) and str(html_tag.get("lang")).strip()
            else None
        )
        declared_dir = (
            str(html_tag.get("dir")).strip().lower()
            if isinstance(html_tag, Tag) and isinstance(html_tag.get("dir"), str) and str(html_tag.get("dir")).strip()
            else None
        )
        has_dir_rtl = declared_dir == "rtl"

        unmirrored_arrows: list[str] = []
        bidi_unisolated: list[str] = []
        body = soup.find("body") or soup
        for tag in body.find_all(True):
            if tag.name in {"script", "style"}:
                continue
            sel = build_hierarchical_selector(tag)
            classes = tag.get("class")
            if isinstance(classes, list) and any(_DIRECTIONAL_ICON_CLASS_RE.search(str(c)) for c in classes):
                unmirrored_arrows.append(sel)

            direct_text = " ".join(str(s) for s in tag.find_all(string=True, recursive=False)).strip()
            if not direct_text:
                continue
            if _DIRECTIONAL_GLYPH_RE.search(direct_text):
                unmirrored_arrows.append(sel)
            if not _has_bdi_ancestor(tag) and tag.name != "a" and _has_rtl_ancestor(tag):
                dir_attr = tag.get("dir")
                if not (isinstance(dir_attr, str) and dir_attr.strip().lower() == "ltr"):
                    stripped = _TEMPLATE_VAR_RE.sub(" ", direct_text)
                    if _BIDI_EMBEDDED_LTR_RE.search(stripped):
                        bidi_unisolated.append(sel)

        # Check clipping risk in Urdu/Arabic scripts (1.15x glyph width & Nastaliq/Naskh line height)
        clipping_selectors: list[str] = []
        for rtl_code in rtl_codes_to_sim:
            rtl_locale_obj = next((t for t in loaded_rtl if t.locale == rtl_code), None)
            lang_matches = (
                declared_lang is not None
                and normalize_base_lang(declared_lang) == normalize_base_lang(rtl_code)
            )
            local_clips: list[str] = []
            for g_entry in (grouped_rules.values() if expansion_factor > 0.0 else ()):
                props = g_entry["props"]
                raw_w = props.get("width", "")
                raw_h = props.get("height", "")
                w_m = _PX_RE.match(raw_w.strip()) if raw_w else None
                h_m = _PX_RE.match(raw_h.strip()) if raw_h else None
                has_clip = (
                    props.get("overflow", "").strip().lower() == "hidden"
                    or props.get("white-space", "").strip().lower() == "nowrap"
                )
                i18n_key = g_entry["i18n_keys"][0] if g_entry["i18n_keys"] else None
                rtl_text = rtl_locale_obj.get_text(i18n_key) if (rtl_locale_obj and i18n_key) else None
                if w_m and rtl_text:
                    est_rtl_px = round(len(rtl_text) * _CHAR_WIDTH_PX * _RTL_SCRIPT_WIDTH_MULTIPLIER + _CONTAINER_PADDING_PX, 1)
                    if est_rtl_px > float(w_m.group(1)) and has_clip:
                        local_clips.append(g_entry["selector"])
                elif h_m and props.get("overflow", "").strip().lower() == "hidden":
                    local_clips.append(g_entry["selector"])

            clipping_selectors = sorted(set(local_clips))
            # Skip complaining about RTL on a template explicitly marked lang="de" dir="ltr" unless RTL audit is forced
            is_explicit_ltr_template = (
                declared_lang is not None
                and normalize_base_lang(declared_lang) not in RTL_LOCALES
                and declared_dir == "ltr"
            )
            issues_found = (
                (not has_dir_rtl and not is_explicit_ltr_template)
                or (has_dir_rtl and declared_lang is not None and not lang_matches)
                or bool(unmirrored_arrows)
                or bool(bidi_unisolated)
                or bool(clipping_selectors)
            )
            notes_parts: list[str] = []
            if not has_dir_rtl and not is_explicit_ltr_template:
                notes_parts.append("missing dir='rtl'")
            if has_dir_rtl and declared_lang and not lang_matches:
                notes_parts.append(f"lang='{declared_lang}' mismatches simulated RTL locale '{rtl_code}'")
            if unmirrored_arrows:
                notes_parts.append(f"un-mirrored arrow(s) at {', '.join(unmirrored_arrows)}")
            if bidi_unisolated:
                notes_parts.append(f"un-isolated LTR tokens at {', '.join(bidi_unisolated)}")
            if clipping_selectors:
                notes_parts.append(f"RTL script clipping risk at {', '.join(clipping_selectors)}")

            rtl_cases.append(
                RTLSimulationCase(
                    file=display_path,
                    target_locale=rtl_code,
                    declared_lang=declared_lang,
                    declared_dir=declared_dir,
                    has_dir_rtl=has_dir_rtl,
                    lang_matches_locale=lang_matches,
                    unmirrored_arrows=sorted(set(unmirrored_arrows)),
                    bidi_unisolated_selectors=sorted(set(bidi_unisolated)),
                    clipping_risk_selectors=clipping_selectors,
                    passed=not issues_found,
                    notes="; ".join(notes_parts) if notes_parts else "Passed RTL script simulation.",
                )
            )

            # Emit an explicit R06 defect if template lacks dir="rtl" and is not explicitly an LTR page
            if (
                not has_dir_rtl
                and not is_explicit_ltr_template
                and display_path not in existing_r06_missing_dir
            ):
                existing_r06_missing_dir.add(display_path)
                add_defect(
                    rule_id="R06",
                    severity=Severity.CRITICAL,
                    message=f"[RTL Simulation ({rtl_code})] Template lacks dir=\"rtl\" on <html>.",
                    location=DefectLocation(file=display_path, locale=rtl_code, selector="html", line=1),
                    actual_value=f'lang="{declared_lang}" dir="{declared_dir}"',
                    metrics={"rtl_simulation": True, "target_locale": rtl_code},
                    suggested_fix=f'Update root element to `<html lang="{rtl_code}" dir="rtl">`.',
                )

            # Emit R08 defect when template declares a different RTL lang in targeted single-RTL runs
            if (
                has_dir_rtl
                and declared_lang
                and not lang_matches
                and rtl_locale_obj is not None
                and (len(loaded_rtl) == 1 or normalize_base_lang(declared_lang) not in {normalize_base_lang(c) for c in rtl_codes_to_sim})
            ):
                add_defect(
                    rule_id="R08",
                    severity=Severity.MEDIUM,
                    message=(
                        f"[RTL Script Simulation ({rtl_code})] Template declares lang=\"{declared_lang}\" "
                        f"while rendering '{rtl_code}' script; font shaping (Nastaliq vs Naskh) requires matching lang=\"{rtl_code}\"."
                    ),
                    location=DefectLocation(
                        file=display_path,
                        locale=rtl_code,
                        selector="html",
                        line=getattr(html_tag, "sourceline", 1) if isinstance(html_tag, Tag) else 1,
                    ),
                    baseline_value=f'lang="{rtl_code}" dir="rtl"',
                    actual_value=f'lang="{declared_lang}" dir="{declared_dir}"',
                    metrics={
                        "issue": "rtl_lang_mismatch",
                        "expected_lang": rtl_code,
                        "declared_lang": declared_lang,
                        "rtl_css_patch": {
                            "before": f'<html lang="{declared_lang}" dir="{declared_dir}">',
                            "after": f'<html lang="{rtl_code}" dir="rtl">',
                        },
                    },
                    suggested_fix=f'Set dynamic `<html lang="{rtl_code}" dir="rtl">` when serving {rtl_code} locale.',
                )

    summary = SimulationSummary(
        expansion_factor=expansion_factor,
        expansion_target_locale="de",
        expansion_cases_evaluated=len(expansion_cases),
        expansion_overflow_count=sum(
            1 for c in expansion_cases if c.overflows_at_35pct or c.overflows_actual
        ),
        expansion_cases=expansion_cases,
        rtl_locales_simulated=rtl_codes_to_sim,
        rtl_cases_evaluated=len(rtl_cases),
        rtl_issue_count=sum(1 for c in rtl_cases if not c.passed),
        rtl_cases=rtl_cases,
    )
    return new_defects, summary, next_id
