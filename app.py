"""Interactive Streamlit i18n QA Studio UI, human triage workflow, and export dashboard."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Optional

import yaml
from bs4 import BeautifulSoup, Tag

from main import run_validation
from src.exporter import (
    TRIAGE_CONFIRMED,
    TRIAGE_IGNORE,
    TRIAGE_OPTIONS,
    TRIAGE_REVIEW,
    apply_locale_patches,
    compute_triage_counts,
    extract_before_after,
    format_category_label,
    generate_csv_report,
    generate_html_report,
    sort_defects_by_severity,
    validate_exported_patch,
)
from src.locale_parser import load_locale_file
from src.schema import Defect, ParityReport

PROJECT_ROOT = Path(__file__).resolve().parent
FIXTURES_DIR = PROJECT_ROOT / "fixtures"
LOCALES_DIR = FIXTURES_DIR / "locales"
TEMPLATES_DIR = FIXTURES_DIR / "templates"

BUILTIN_LOCALE_FILES: dict[str, Path] = {
    "ur": LOCALES_DIR / "ur.json",
    "ar": LOCALES_DIR / "ar.yaml",
    "de": LOCALES_DIR / "de.json",
}

DEFAULT_TEMPLATE_BY_LOCALE: dict[str, str] = {
    "ur": "dashboard.html",
    "ar": "profile.html",
    "de": "checkout.html",
}

AVAILABLE_TEMPLATES: list[str] = [
    "dashboard.html",
    "profile.html",
    "checkout.html",
    "login.html",
]


def prepare_template_preview_html(
    raw_html: str,
    *,
    preview_dir: str,
    locale_code: str,
    parsed_entries: Optional[dict[str, Any]] = None,
    simulate_expansion: bool = False,
) -> str:
    """Inject live dir/lang attributes and localized strings into an HTML template for preview."""
    soup = BeautifulSoup(raw_html, "html.parser")
    html_tag = soup.find("html")
    if isinstance(html_tag, Tag):
        html_tag["dir"] = preview_dir
        html_tag["lang"] = locale_code

    # Hydrate data-i18n elements with target locale text when available
    if parsed_entries:
        for tag in soup.find_all(attrs={"data-i18n": True}):
            if not isinstance(tag, Tag):
                continue
            key = str(tag.get("data-i18n") or "").strip()
            entry = parsed_entries.get(key)
            if not entry:
                continue
            val = (
                entry.plural_forms.get("other") or next(iter(entry.plural_forms.values()), "")
                if getattr(entry, "kind", None) == "plural_group"
                else getattr(entry, "value", None)
            )
            if val:
                display_val = str(val)
                if simulate_expansion and locale_code == "de":
                    tag["title"] = f"Actual DE ({len(display_val)} chars)"
                # Only replace leaf text so nested <bdi>/<span> elements stay intact
                if not tag.find_all(True):
                    tag.string = display_val

    # Inject subtle preview banner style so container boundaries are easy to inspect visually
    head = soup.find("head")
    if isinstance(head, Tag):
        preview_style = soup.new_tag("style")
        preview_style.string = (
            "body { font-family: system-ui, -apple-system, sans-serif; padding: 16px; background: #ffffff; color: #0f172a; } "
            "[data-i18n] { outline: 1px dashed rgba(37, 99, 235, 0.25); outline-offset: 2px; }"
        )
        head.append(preview_style)

    return str(soup)


def _load_raw_mapping(path: Path) -> dict[str, Any]:
    """Safely load a JSON/YAML mapping for patching, returning {} on empty or malformed files."""
    raw_text = path.read_text(encoding="utf-8-sig")
    if not raw_text.strip():
        return {}
    try:
        data = json.loads(raw_text) if path.suffix.lower() == ".json" else yaml.safe_load(raw_text)
    except (json.JSONDecodeError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def _execute_audit(
    *,
    baseline_bytes: bytes,
    baseline_name: str,
    target_bytes: bytes,
    target_name: str,
    template_bytes: bytes,
    template_name: str,
    sim_expansion_enabled: bool,
    expansion_threshold: float,
    ai_mode: str,
    target_locale_code: str,
) -> tuple[ParityReport, dict[str, Any], dict[str, Any], dict[str, Any], str]:
    """Run the full 10-rule validator + simulation pipeline inside an isolated workspace."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        loc_dir = tmp_dir / "locales"
        tmpl_dir = tmp_dir / "templates"
        loc_dir.mkdir(parents=True, exist_ok=True)
        tmpl_dir.mkdir(parents=True, exist_ok=True)

        base_path = loc_dir / baseline_name
        tgt_path = loc_dir / target_name
        html_path = tmpl_dir / template_name
        out_path = tmp_dir / "report.json"

        base_path.write_bytes(baseline_bytes)
        tgt_path.write_bytes(target_bytes)
        html_path.write_bytes(template_bytes)

        report = run_validation(
            project_root=tmp_dir,
            locales_dir=loc_dir,
            templates_dir=tmpl_dir,
            baseline_name=baseline_name,
            output_path=out_path,
            locale_files=[tgt_path],
            template_files=[html_path],
            expansion_threshold=expansion_threshold,
            sim_expansion_factor=0.35 if sim_expansion_enabled else 0.0,
            rtl_locales=[target_locale_code] if target_locale_code in {"ar", "ur"} else ["ar", "ur"],
            ai_mode=ai_mode,
        )

        target_data = _load_raw_mapping(tgt_path)
        parsed_base = load_locale_file(base_path, root_dir=tmp_dir)
        parsed_target = load_locale_file(tgt_path, root_dir=tmp_dir)
        raw_html = html_path.read_text(encoding="utf-8-sig")
        return report, target_data, parsed_base.entries, parsed_target.entries, raw_html


def _sync_triage_state(defects: list[Defect]) -> dict[str, str]:
    """Ensure every defect has an initialized triage status synced with Streamlit widget keys."""
    import streamlit as st

    triage_map: dict[str, str] = st.session_state.setdefault("triage_map", {})
    for d in defects:
        widget_key = f"triage_select_{d.id}"
        if widget_key in st.session_state:
            triage_map[d.id] = st.session_state[widget_key]
        elif d.id not in triage_map:
            triage_map[d.id] = TRIAGE_CONFIRMED
    return triage_map


def run_studio_app() -> None:
    """Render the interactive Streamlit i18n QA Studio UI."""
    import streamlit as st
    import streamlit.components.v1 as components

    st.set_page_config(
        page_title="i18n & RTL QA Studio",
        page_icon="🌐",
        layout="wide",
    )

    st.title("🌐 AI Localization (i18n) & RTL Layout QA Studio")
    st.caption(
        "Audit JSON/YAML locales and HTML/CSS templates across 10 rules (R01–R10), "
        "inspect side-by-side patches, triage findings, and export patched artifacts."
    )

    # --- Sidebar / Input Panel ---
    with st.sidebar:
        st.header("Input & Audit Configuration")
        input_mode = st.radio(
            "Input Source",
            ["Load Built-in Fixtures", "Upload Custom Files"],
            index=0,
        )

        target_lang = st.selectbox(
            "Target Language Switcher",
            options=["ur", "ar", "de"],
            index=0,
            help="Select target locale code (ur=Urdu, ar=Arabic, de=German).",
        )

        default_dir_idx = 0 if target_lang in {"ur", "ar"} else 1
        preview_dir = st.radio(
            "LTR vs. RTL Preview Toggle",
            options=["rtl", "ltr"],
            index=default_dir_idx,
            format_func=lambda d: 'dir="rtl" (Right-to-Left)' if d == "rtl" else 'dir="ltr" (Left-to-Right)',
        )

        sim_35_enabled = st.checkbox(
            "Enable +35% German Expansion Simulation",
            value=True,
        )
        expansion_threshold_pct = st.slider(
            "String Expansion Limit (R05 %)",
            min_value=15,
            max_value=100,
            value=40,
            step=5,
        )
        ai_mode = st.selectbox(
            "AI Repair Mode (R10)",
            options=["auto", "fallback", "gemini", "openai", "off"],
            index=0,
        )

        baseline_bytes: Optional[bytes] = None
        baseline_name = "en.json"
        target_bytes: Optional[bytes] = None
        target_name = f"{target_lang}.json"
        template_bytes: Optional[bytes] = None
        template_name = DEFAULT_TEMPLATE_BY_LOCALE[target_lang]

        if input_mode == "Load Built-in Fixtures":
            default_tmpl = DEFAULT_TEMPLATE_BY_LOCALE[target_lang]
            template_name = st.selectbox(
                "HTML Template Fixture",
                options=AVAILABLE_TEMPLATES,
                index=AVAILABLE_TEMPLATES.index(default_tmpl),
            )
            base_file = LOCALES_DIR / "en.json"
            tgt_file = BUILTIN_LOCALE_FILES[target_lang]
            tmpl_file = TEMPLATES_DIR / template_name
            baseline_bytes = base_file.read_bytes()
            target_bytes = tgt_file.read_bytes()
            target_name = tgt_file.name
            template_bytes = tmpl_file.read_bytes()
        else:
            up_base = st.file_uploader("Upload Baseline Locale (JSON)", type=["json"])
            up_tgt = st.file_uploader("Upload Target Locale (JSON/YAML)", type=["json", "yaml", "yml"])
            up_html = st.file_uploader("Upload HTML Template", type=["html", "htm"])
            if up_base and up_tgt and up_html:
                baseline_bytes = up_base.getvalue()
                baseline_name = up_base.name
                target_bytes = up_tgt.getvalue()
                target_name = up_tgt.name
                template_bytes = up_html.getvalue()
                template_name = up_html.name
                target_lang = Path(target_name).stem

        run_clicked = st.button("Run QA Audit", type="primary", use_container_width=True)

    if baseline_bytes is None or target_bytes is None or template_bytes is None:
        st.info("Upload a baseline JSON, target JSON/YAML, and HTML template in the sidebar to run the QA Studio.")
        return

    dataset_sig = (
        input_mode,
        baseline_name,
        target_name,
        template_name,
        len(baseline_bytes),
        len(target_bytes),
        len(template_bytes),
        sim_35_enabled,
        expansion_threshold_pct,
        ai_mode,
    )

    if run_clicked or st.session_state.get("dataset_sig") != dataset_sig:
        report, target_data, baseline_entries, parsed_entries, raw_html = _execute_audit(
            baseline_bytes=baseline_bytes,
            baseline_name=baseline_name,
            target_bytes=target_bytes,
            target_name=target_name,
            template_bytes=template_bytes,
            template_name=template_name,
            sim_expansion_enabled=sim_35_enabled,
            expansion_threshold=expansion_threshold_pct / 100.0,
            ai_mode=ai_mode,
            target_locale_code=target_lang,
        )
        st.session_state["dataset_sig"] = dataset_sig
        st.session_state["report"] = report
        st.session_state["target_data"] = target_data
        st.session_state["baseline_entries"] = baseline_entries
        st.session_state["parsed_entries"] = parsed_entries
        st.session_state["raw_html"] = raw_html
        # Reset triage state when switching datasets
        st.session_state["triage_map"] = {d.id: TRIAGE_CONFIRMED for d in report.defects}
        for d in report.defects:
            st.session_state[f"triage_select_{d.id}"] = TRIAGE_CONFIRMED

    report: ParityReport = st.session_state["report"]
    target_data: dict[str, Any] = st.session_state["target_data"]
    baseline_entries: dict[str, Any] = st.session_state.get("baseline_entries", {})
    parsed_entries: dict[str, Any] = st.session_state["parsed_entries"]
    raw_html: str = st.session_state["raw_html"]

    triage_map = _sync_triage_state(report.defects)
    triage_counts = compute_triage_counts(report.defects, triage_map)

    # --- Top KPI Parity Score Card ---
    st.subheader("QA Parity & Triage Overview")
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("QA Score", f"{report.summary.qa_score}/100", delta=report.summary.overall_status)
    k2.metric("Total Defects", report.summary.total_defects)
    k3.metric("Confirmed Bugs", triage_counts[TRIAGE_CONFIRMED])
    k4.metric("Ignored Brand Terms", triage_counts[TRIAGE_IGNORE])
    k5.metric("Needs Linguist Review", triage_counts[TRIAGE_REVIEW])
    k6.metric("Variable Guardrail", f"{report.ai_repair.variable_guardrail_passed_pct:.1f}%")

    # --- Live LTR vs. RTL Template Preview ---
    with st.expander(f"Live Template Preview ({template_name} — {preview_dir.upper()})", expanded=True):
        preview_html = prepare_template_preview_html(
            raw_html,
            preview_dir=preview_dir,
            locale_code=target_lang,
            parsed_entries=parsed_entries,
            simulate_expansion=sim_35_enabled,
        )
        components.html(preview_html, height=340, scrolling=True)

    # --- Severity & Category Filter Bar ---
    st.subheader("Defect Filter & Triage Queue")
    f1, f2, f3 = st.columns(3)
    available_sevs = ["Critical", "High", "Medium", "Low"]
    available_cats = sorted(
        {format_category_label(d.category.value) for d in report.defects}
        | {"Key Parity", "Placeholder", "RTL Layout", "Overflow"}
    )
    selected_sevs = f1.multiselect("Filter by Severity", options=available_sevs, default=available_sevs)
    selected_cats = f2.multiselect("Filter by Category", options=available_cats, default=available_cats)
    selected_triage = f3.multiselect(
        "Filter by Triage Status",
        options=list(TRIAGE_OPTIONS),
        default=list(TRIAGE_OPTIONS),
    )

    ordered_defects = sort_defects_by_severity(report.defects)
    filtered_defects = [
        d
        for d in ordered_defects
        if d.severity.value.capitalize() in selected_sevs
        and format_category_label(d.category.value) in selected_cats
        and triage_map.get(d.id, TRIAGE_CONFIRMED) in selected_triage
    ]

    st.caption(f"Showing **{len(filtered_defects)}** of **{len(report.defects)}** defects (sorted Critical → Low).")

    # --- Side-by-Side Patch Inspector & Human QA Triage ---
    patches_by_id = {p.defect_id: p for p in report.patches}
    for idx, defect in enumerate(filtered_defects):
        sev_label = defect.severity.value.upper()
        cat_label = format_category_label(defect.category.value)
        current_status = triage_map.get(defect.id, TRIAGE_CONFIRMED)
        target_label = defect.location.canonical_target or defect.location.file
        header = f"[{sev_label}] {defect.id} • {defect.rule_id} ({cat_label}) • {target_label} — {current_status}"

        with st.expander(header, expanded=(idx < 3)):
            st.markdown(f"**Finding:** {defect.message}")
            if defect.metrics.get("variable_guardrail"):
                vg = defect.metrics["variable_guardrail"]
                st.caption(
                    f"Variable Guardrail: expected={vg.get('expected_tokens', [])} • "
                    f"preserved_all={vg.get('preserved_all')} • auto_repaired={vg.get('auto_repaired')}"
                )

            before_val, after_val = extract_before_after(defect, patches_by_id)
            code_lang = "css" if defect.rule_id in {"R07", "R08", "R09"} and defect.location.selector else "text"
            if defect.location.file.endswith((".html", ".htm")) and "<" in after_val and ">" in after_val and "{" not in after_val:
                code_lang = "html"

            col_before, col_after = st.columns(2)
            with col_before:
                st.markdown("**Before (Broken String / Physical CSS)**")
                st.code(before_val, language=code_lang)
            with col_after:
                st.markdown("**After (Recommended Localized / Logical CSS Fix)**")
                st.code(after_val, language=code_lang)

            widget_key = f"triage_select_{defect.id}"
            if widget_key not in st.session_state:
                st.session_state[widget_key] = current_status
            st.radio(
                "Human QA Review Status",
                options=list(TRIAGE_OPTIONS),
                key=widget_key,
                horizontal=True,
            )

    # --- One-Click Export Bar ---
    st.divider()
    st.subheader("One-Click Export Bar")

    active_triage = _sync_triage_state(report.defects)
    patched_locale_dict = apply_locale_patches(target_data, report.defects, active_triage)
    patched_json_str = json.dumps(patched_locale_dict, ensure_ascii=False, indent=2) + "\n"
    export_check = validate_exported_patch(
        patched_json_str,
        file_format="json",
        baseline_entries=baseline_entries,
    )
    if export_check.valid:
        st.caption(
            f"✅ Export round-trip verified: valid JSON syntax, 100% placeholder parity across "
            f"{export_check.keys_checked} keys."
        )
    else:
        st.warning(
            f"⚠️ Export validation noticed {len(export_check.mismatched_keys)} placeholder mismatch(es) "
            f"from un-confirmed/skipped defects: {export_check.mismatched_keys[:3]}"
        )
    html_report_str = generate_html_report(report, active_triage)
    csv_report_str = generate_csv_report(report, active_triage)

    e1, e2, e3 = st.columns(3)
    with e1:
        st.download_button(
            label=f"⬇️ Download Patched Locale JSON (patched_{target_lang}.json)",
            data=patched_json_str,
            file_name=f"patched_{target_lang}.json",
            mime="application/json",
            use_container_width=True,
        )
    with e2:
        st.download_button(
            label=f"⬇️ Download Prioritized Audit Report (HTML)",
            data=html_report_str,
            file_name=f"localization_qa_report_{target_lang}.html",
            mime="text/html",
            use_container_width=True,
        )
    with e3:
        st.download_button(
            label=f"⬇️ Download Prioritized Audit Report (CSV)",
            data=csv_report_str,
            file_name=f"localization_qa_report_{target_lang}.csv",
            mime="text/csv",
            use_container_width=True,
        )


if __name__ == "__main__":
    run_studio_app()
