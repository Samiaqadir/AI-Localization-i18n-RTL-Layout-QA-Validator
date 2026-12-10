"""Patch application and JSON/CSV/HTML export engine for Phase 3 QA triage."""

from __future__ import annotations

import copy
import csv
import html
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Optional

import yaml

from src.locale_parser import LocaleEntry, analyze_placeholders, flatten_locale_dict, load_locale_file
from src.schema import Defect, ParityReport, PatchSnippet

TRIAGE_CONFIRMED = "Confirmed Bug"
TRIAGE_IGNORE = "Intentional Brand Term (Ignore)"
TRIAGE_REVIEW = "Needs Native Linguist Review"

TRIAGE_OPTIONS: tuple[str, ...] = (
    TRIAGE_CONFIRMED,
    TRIAGE_IGNORE,
    TRIAGE_REVIEW,
)

SEVERITY_ORDER: dict[str, int] = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "info": 4,
}

CATEGORY_LABELS: dict[str, str] = {
    "locale_parity": "Key Parity",
    "placeholder": "Placeholder",
    "pluralization": "Pluralization",
    "untranslated": "Untranslated",
    "text_expansion": "Text Expansion",
    "rtl_attributes": "RTL Layout",
    "non_logical_css": "RTL Layout",
    "directional_layout": "RTL Layout",
    "overflow_risk": "Overflow",
    "ai_semantic_qa": "AI Semantic QA",
}

CSV_HEADERS: list[str] = [
    "Defect ID",
    "Severity",
    "Category",
    "Rule ID",
    "Locale",
    "Location",
    "Triage Status",
    "Current Value",
    "Suggested Fix",
]

_SUGGESTED_QUOTED_RE = re.compile(
    r'(?:to:|with:|UI microcopy\):|\):)\s*"((?:[^"\\]|\\.)*)"(?:\s*\(preserved:.*)?$'
)


def sort_defects_by_severity(defects: list[Defect]) -> list[Defect]:
    """Return defects ordered Critical -> High -> Medium -> Low -> Info, then by ID."""
    return sorted(
        defects,
        key=lambda d: (SEVERITY_ORDER.get(d.severity.value, 99), d.id),
    )


def format_category_label(category_value: str) -> str:
    """Map schema DefectCategory enum value to clean UI/report category label."""
    return CATEGORY_LABELS.get(category_value, category_value)


def extract_before_after(
    defect: Defect,
    patches_by_defect: Optional[dict[str, PatchSnippet]] = None,
) -> tuple[str, str]:
    """Extract clean (before, after) strings for side-by-side inspection and reports."""
    t_patch = defect.metrics.get("translation_patch")
    if isinstance(t_patch, dict) and "after" in t_patch:
        before_raw = t_patch.get("before")
        after_raw = t_patch.get("after")
        before_str = (
            json.dumps(before_raw, ensure_ascii=False, indent=2)
            if isinstance(before_raw, dict)
            else str(before_raw if before_raw is not None else "(missing)")
        )
        after_str = (
            json.dumps(after_raw, ensure_ascii=False, indent=2)
            if isinstance(after_raw, dict)
            else str(after_raw)
        )
        return before_str, after_str

    css_patch = defect.metrics.get("rtl_css_patch")
    if isinstance(css_patch, dict) and "after" in css_patch:
        return str(css_patch.get("before", "")), str(css_patch.get("after", ""))

    if patches_by_defect and defect.id in patches_by_defect:
        p = patches_by_defect[defect.id]
        return p.before, p.after

    before_fallback = (
        defect.actual_value
        if defect.actual_value is not None
        else (defect.baseline_value or "(missing)")
    )
    after_fallback = defect.suggested_fix or ""
    return before_fallback, after_fallback


def _extract_patch_value_for_locale(defect: Defect) -> tuple[bool, Any]:
    """Return (should_delete, replacement_value) for a locale defect, or (False, None)."""
    metrics = defect.metrics or {}
    if defect.rule_id == "R01" and metrics.get("issue") == "orphan_key":
        return True, None

    t_patch = metrics.get("translation_patch")
    if isinstance(t_patch, dict) and "after" in t_patch:
        return False, t_patch["after"]

    fix = defect.suggested_fix or ""
    if not fix:
        return False, None

    # R03 JSON plural map inside suggested_fix
    if defect.rule_id == "R03" and "{" in fix and "}" in fix:
        start = fix.find("{")
        end = fix.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(fix[start : end + 1])
                if isinstance(parsed, dict):
                    return False, parsed
            except json.JSONDecodeError:
                pass

    match = _SUGGESTED_QUOTED_RE.search(fix)
    if match:
        raw_inner = match.group(1)
        try:
            return False, json.loads(f'"{raw_inner}"')
        except json.JSONDecodeError:
            return False, raw_inner

    return False, None


def _set_nested_key(data: dict[str, Any], key_path: str, value: Any) -> None:
    """Assign value inside nested dictionaries along a dot-delimited key path."""
    parts = key_path.split(".")
    cursor = data
    for seg in parts[:-1]:
        existing = cursor.get(seg)
        if not isinstance(existing, dict):
            cursor[seg] = {}
        cursor = cursor[seg]
    cursor[parts[-1]] = value


def _delete_nested_key(data: dict[str, Any], key_path: str) -> None:
    """Remove a leaf key inside nested dictionaries along a dot-delimited key path."""
    parts = key_path.split(".")
    cursor: Any = data
    for seg in parts[:-1]:
        if not isinstance(cursor, dict) or seg not in cursor:
            return
        cursor = cursor[seg]
    if isinstance(cursor, dict):
        cursor.pop(parts[-1], None)


def apply_locale_patches(
    target_data: dict[str, Any],
    defects: list[Any],
    triage_map: dict[str, str],
) -> dict[str, Any]:
    """Apply suggested translation fixes for defects marked 'Confirmed Bug'.

    Defects marked 'Intentional Brand Term (Ignore)' or 'Needs Native Linguist Review'
    (or any non-Confirmed status) are skipped. Preserves nested structure and returns
    a new JSON-serializable dictionary.
    """
    patched = copy.deepcopy(target_data)

    for raw_defect in defects:
        defect = raw_defect if isinstance(raw_defect, Defect) else Defect.model_validate(raw_defect)
        if triage_map.get(defect.id) != TRIAGE_CONFIRMED:
            continue

        key_path = defect.location.key_path
        if not key_path:
            continue

        should_delete, replacement = _extract_patch_value_for_locale(defect)
        if should_delete:
            _delete_nested_key(patched, key_path)
        elif replacement is not None:
            _set_nested_key(patched, key_path, replacement)

    return patched


def compute_triage_counts(defects: list[Defect], triage_map: dict[str, str]) -> dict[str, int]:
    """Count defects across the three human QA triage statuses."""
    counts = {status: 0 for status in TRIAGE_OPTIONS}
    for defect in defects:
        status = triage_map.get(defect.id, TRIAGE_CONFIRMED)
        counts[status] = counts.get(status, 0) + 1
    return counts


def generate_csv_report(report: ParityReport, triage_map: dict[str, str]) -> str:
    """Export a severity-prioritized CSV QA audit report."""
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=CSV_HEADERS)
    writer.writeheader()

    patches_by_id = {p.defect_id: p for p in report.patches}
    for defect in sort_defects_by_severity(report.defects):
        before_val, after_val = extract_before_after(defect, patches_by_id)
        location_str = (
            defect.location.canonical_target
            or defect.location.key_path
            or defect.location.selector
            or defect.location.file
        )
        writer.writerow(
            {
                "Defect ID": defect.id,
                "Severity": defect.severity.value.capitalize(),
                "Category": format_category_label(defect.category.value),
                "Rule ID": defect.rule_id,
                "Locale": defect.location.locale or "-",
                "Location": location_str,
                "Triage Status": triage_map.get(defect.id, TRIAGE_CONFIRMED),
                "Current Value": before_val,
                "Suggested Fix": after_val,
            }
        )

    return output.getvalue()


def generate_html_report(report: ParityReport, triage_map: dict[str, str]) -> str:
    """Export a self-contained HTML Localization QA Audit Report with KPIs and triage badges."""
    ordered = sort_defects_by_severity(report.defects)
    triage_counts = compute_triage_counts(ordered, triage_map)
    patches_by_id = {p.defect_id: p for p in report.patches}

    sev_counts = {
        "critical": report.summary.by_severity.get("critical", 0),
        "high": report.summary.by_severity.get("high", 0),
        "medium": report.summary.by_severity.get("medium", 0),
        "low": report.summary.by_severity.get("low", 0),
    }

    rows_html: list[str] = []
    for defect in ordered:
        sev = defect.severity.value
        triage = triage_map.get(defect.id, TRIAGE_CONFIRMED)
        triage_cls = (
            "triage-confirmed"
            if triage == TRIAGE_CONFIRMED
            else ("triage-ignore" if triage == TRIAGE_IGNORE else "triage-review")
        )
        cat_label = format_category_label(defect.category.value)
        loc = (
            defect.location.canonical_target
            or defect.location.key_path
            or defect.location.selector
            or defect.location.file
        )
        before_val, after_val = extract_before_after(defect, patches_by_id)

        rows_html.append(
            f"""
            <tr>
              <td class="mono"><strong>{html.escape(defect.id)}</strong><br><span class="chip">{html.escape(defect.rule_id)}</span></td>
              <td><span class="badge sev-{html.escape(sev)}">{html.escape(sev.upper())}</span></td>
              <td>{html.escape(cat_label)}</td>
              <td class="mono">{html.escape(defect.location.locale or "-")}</td>
              <td><code class="loc-code">{html.escape(loc)}</code><div class="msg">{html.escape(defect.message)}</div></td>
              <td><span class="badge {triage_cls}">{html.escape(triage)}</span></td>
              <td><pre class="code-before">{html.escape(before_val)}</pre></td>
              <td><pre class="code-after">{html.escape(after_val)}</pre></td>
            </tr>"""
        )

    locale_cards: list[str] = []
    for ls in report.locale_summaries:
        locale_cards.append(
            f'<div class="mini-card"><strong>{html.escape(ls.locale.upper())}</strong> ({html.escape(ls.format.upper())}, {html.escape(ls.direction.upper())}) &mdash; '
            f'Parity: <strong>{ls.key_parity_pct:.2f}%</strong> ({ls.present_keys}/{ls.total_baseline_keys}) &bull; Defects: <strong>{ls.defect_count}</strong></div>'
        )

    status = report.summary.overall_status
    status_cls = "status-pass" if status == "PASS" else ("status-warn" if status == "WARN" else "status-fail")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Localization &amp; RTL QA Audit Report</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 28px 24px 48px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: #f8fafc;
      color: #0f172a;
      line-height: 1.5;
    }}
    .wrap {{ max-width: 1360px; margin: 0 auto; }}
    .header {{
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 12px;
      padding: 20px 24px;
      margin-bottom: 18px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
    }}
    h1 {{ margin: 0; font-size: 1.4rem; }}
    .meta {{ color: #475569; font-size: 0.875rem; margin-top: 4px; }}
    .kpis {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
      gap: 12px;
      margin-bottom: 18px;
    }}
    .kpi {{
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 10px;
      padding: 14px 16px;
    }}
    .kpi-label {{ font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.05em; color: #64748b; font-weight: 600; }}
    .kpi-val {{ font-size: 1.55rem; font-weight: 700; margin-top: 4px; }}
    .kpi-sub {{ font-size: 0.8rem; color: #475569; margin-top: 2px; }}
    .mini-grid {{ display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 18px; }}
    .mini-card {{
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 8px;
      padding: 10px 14px;
      font-size: 0.85rem;
    }}
    .panel {{
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 12px;
      overflow-x: auto;
    }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.83rem; }}
    th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid #e2e8f0; vertical-align: top; }}
    th {{ background: #f1f5f9; font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.04em; color: #475569; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    .badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.72rem;
      font-weight: 600;
      white-space: nowrap;
    }}
    .status-fail, .sev-critical {{ background: #fef2f2; color: #dc2626; border: 1px solid #fecaca; }}
    .sev-high {{ background: #fff7ed; color: #ea580c; border: 1px solid #fed7aa; }}
    .status-warn, .sev-medium {{ background: #fffbeb; color: #d97706; border: 1px solid #fde68a; }}
    .sev-low, .sev-info {{ background: #f0f9ff; color: #0284c7; border: 1px solid #bae6fd; }}
    .status-pass {{ background: #f0fdf4; color: #16a34a; border: 1px solid #bbf7d0; }}
    .triage-confirmed {{ background: #fef2f2; color: #991b1b; border: 1px solid #fecaca; }}
    .triage-ignore {{ background: #f1f5f9; color: #475569; border: 1px solid #cbd5e1; }}
    .triage-review {{ background: #eff6ff; color: #1d4ed8; border: 1px solid #bfdbfe; }}
    .chip {{
      display: inline-block;
      margin-top: 4px;
      padding: 1px 6px;
      background: #f1f5f9;
      border: 1px solid #cbd5e1;
      border-radius: 5px;
      font-size: 0.72rem;
    }}
    .loc-code {{ font-size: 0.78rem; color: #1e293b; word-break: break-word; }}
    .msg {{ margin-top: 4px; color: #475569; font-size: 0.78rem; }}
    pre {{
      margin: 0;
      padding: 7px 9px;
      border-radius: 6px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 0.76rem;
      white-space: pre-wrap;
      word-break: break-word;
      max-width: 280px;
    }}
    .code-before {{ background: #fef2f2; border: 1px solid #fecaca; color: #7f1d1d; }}
    .code-after {{ background: #f0fdf4; border: 1px solid #bbf7d0; color: #14532d; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header class="header">
      <div>
        <h1>AI Localization (i18n) &amp; RTL Layout QA Audit Report</h1>
        <div class="meta">Baseline: {html.escape(report.baseline_file)} ({html.escape(report.baseline_locale)}) &bull; Generated: {html.escape(report.generated_at)} &bull; AI Mode: {html.escape(report.ai_repair.mode)}</div>
      </div>
      <div><span class="badge {status_cls}">{html.escape(status)} &bull; QA Score {report.summary.qa_score}/100</span></div>
    </header>

    <section class="kpis">
      <div class="kpi">
        <div class="kpi-label">QA Score</div>
        <div class="kpi-val">{report.summary.qa_score}/100</div>
        <div class="kpi-sub">Critical: {sev_counts['critical']} | High: {sev_counts['high']} | Med: {sev_counts['medium']} | Low: {sev_counts['low']}</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Total Defects</div>
        <div class="kpi-val">{report.summary.total_defects}</div>
        <div class="kpi-sub">Deterministic: {report.summary.deterministic_defects} | AI: {report.summary.ai_assisted_defects}</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Confirmed Bugs</div>
        <div class="kpi-val">{triage_counts[TRIAGE_CONFIRMED]}</div>
        <div class="kpi-sub">Included in Patched Locale JSON</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Brand Terms (Ignored)</div>
        <div class="kpi-val">{triage_counts[TRIAGE_IGNORE]}</div>
        <div class="kpi-sub">Skipped during patching</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Needs Linguist Review</div>
        <div class="kpi-val">{triage_counts[TRIAGE_REVIEW]}</div>
        <div class="kpi-sub">Guardrail: {report.ai_repair.variable_guardrail_passed_pct:.1f}% pass</div>
      </div>
    </section>

    <div class="mini-grid">
      {"".join(locale_cards)}
    </div>

    <section class="panel">
      <table>
        <thead>
          <tr>
            <th>ID / Rule</th>
            <th>Severity</th>
            <th>Category</th>
            <th>Locale</th>
            <th>Location &amp; Finding</th>
            <th>Triage Status</th>
            <th>Before</th>
            <th>After (Suggested Fix)</th>
          </tr>
        </thead>
        <tbody>
          {"".join(rows_html)}
        </tbody>
      </table>
    </section>
  </div>
</body>
</html>
"""


@dataclass
class ExportValidationResult:
    """Result of re-parsing exported JSON/YAML and validating placeholder token parity."""

    valid: bool
    syntax_ok: bool
    placeholder_parity_ok: bool
    file_format: Literal["json", "yaml"]
    keys_checked: int
    mismatched_keys: list[str] = field(default_factory=list)
    syntax_error: Optional[str] = None


def _extract_tokens_for_entry(entry: LocaleEntry) -> tuple[list[str], list[str]]:
    """Collect placeholder tokens and syntax errors across scalar, ICU, or plural_group entries."""
    if entry.kind == "plural_group":
        tokens: list[str] = []
        errors: list[str] = []
        for form_text in entry.plural_forms.values():
            toks, errs = analyze_placeholders(form_text)
            for t in toks:
                if t not in tokens:
                    tokens.append(t)
            errors.extend(errs)
        return tokens, errors
    return analyze_placeholders(entry.value or "")


def validate_exported_patch(
    exported_text: str,
    *,
    file_format: Literal["json", "yaml"] = "json",
    baseline_entries: Optional[dict[str, LocaleEntry]] = None,
    baseline_path: Optional[Path] = None,
    baseline_data: Optional[dict[str, Any]] = None,
) -> ExportValidationResult:
    """Re-parse exported JSON/YAML and verify zero syntax errors and 100% placeholder parity."""
    if not exported_text or not exported_text.strip():
        return ExportValidationResult(
            valid=False,
            syntax_ok=False,
            placeholder_parity_ok=False,
            file_format=file_format,
            keys_checked=0,
            syntax_error="Exported payload is empty.",
        )

    try:
        parsed_obj = (
            json.loads(exported_text)
            if file_format == "json"
            else yaml.safe_load(exported_text)
        )
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        return ExportValidationResult(
            valid=False,
            syntax_ok=False,
            placeholder_parity_ok=False,
            file_format=file_format,
            keys_checked=0,
            syntax_error=f"{type(exc).__name__}: {exc}",
        )

    if not isinstance(parsed_obj, dict):
        return ExportValidationResult(
            valid=False,
            syntax_ok=False,
            placeholder_parity_ok=False,
            file_format=file_format,
            keys_checked=0,
            syntax_error=f"Exported root must be a dict/mapping, got {type(parsed_obj).__name__}.",
        )

    exported_entries = flatten_locale_dict(parsed_obj)

    if baseline_entries is None:
        if baseline_path is not None:
            baseline_entries = load_locale_file(baseline_path).entries
        elif baseline_data is not None:
            baseline_entries = flatten_locale_dict(baseline_data)
        else:
            baseline_entries = {}

    mismatched: list[str] = []
    keys_checked = 0
    for key, exp_entry in exported_entries.items():
        exp_tokens, exp_errs = _extract_tokens_for_entry(exp_entry)
        if exp_errs:
            mismatched.append(f"{key}: syntax errors {exp_errs}")
        if key in baseline_entries:
            keys_checked += 1
            base_tokens, _ = _extract_tokens_for_entry(baseline_entries[key])
            if not set(base_tokens).issubset(set(exp_tokens)):
                missing = sorted(set(base_tokens) - set(exp_tokens))
                mismatched.append(f"{key}: missing {missing}")

    parity_ok = len(mismatched) == 0
    return ExportValidationResult(
        valid=(True and parity_ok),
        syntax_ok=True,
        placeholder_parity_ok=parity_ok,
        file_format=file_format,
        keys_checked=keys_checked,
        mismatched_keys=mismatched,
    )
