"""CLI entry point for the AI Localization (i18n) & RTL Layout QA Validator."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional

from src.ai_repair import run_ai_qa_and_repair
from src.dom_analyzer import analyze_templates
from src.locale_parser import ParsedLocale, load_locale_file, validate_locales
from src.schema import Defect, ParityReport, ReportSummary, Severity

SEVERITY_PENALTY: dict[str, float] = {
    Severity.CRITICAL.value: 6.0,
    Severity.HIGH.value: 3.0,
    Severity.MEDIUM.value: 1.5,
    Severity.LOW.value: 0.5,
    Severity.INFO.value: 0.0,
}


def build_report_summary(defects: list[Defect]) -> ReportSummary:
    """Compute aggregate defect counts, overall QA status, and 0-100 score."""
    by_severity: dict[str, int] = {}
    by_rule: dict[str, int] = {}
    by_category: dict[str, int] = {}
    det_count = 0
    ai_count = 0
    penalty = 0.0

    for defect in defects:
        sev = defect.severity.value
        by_severity[sev] = by_severity.get(sev, 0) + 1
        by_rule[defect.rule_id] = by_rule.get(defect.rule_id, 0) + 1
        cat = defect.category.value
        by_category[cat] = by_category.get(cat, 0) + 1
        if defect.source == "deterministic":
            det_count += 1
        else:
            ai_count += 1
        penalty += SEVERITY_PENALTY.get(sev, 1.0)

    if by_severity.get(Severity.CRITICAL.value, 0) > 0 or by_severity.get(Severity.HIGH.value, 0) > 0:
        status = "FAIL"
    elif defects:
        status = "WARN"
    else:
        status = "PASS"

    qa_score = round(100.0 / (1.0 + penalty / 40.0), 1) if penalty > 0 else 100.0
    return ReportSummary(
        total_defects=len(defects),
        deterministic_defects=det_count,
        ai_assisted_defects=ai_count,
        by_severity=dict(sorted(by_severity.items())),
        by_rule=dict(sorted(by_rule.items())),
        by_category=dict(sorted(by_category.items())),
        overall_status=status,
        qa_score=qa_score,
    )


def run_validation(
    *,
    project_root: Path,
    locales_dir: Path,
    templates_dir: Path,
    baseline_name: str = "en.json",
    output_path: Path,
    expansion_threshold: float = 0.40,
    rtl_locales: Optional[list[str]] = None,
    ai_mode: str = "auto",
    ai_model: Optional[str] = None,
) -> ParityReport:
    """Execute the end-to-end i18n and RTL layout validation pipeline."""
    baseline_path = locales_dir / baseline_name
    if not baseline_path.is_file():
        raise FileNotFoundError(f"Baseline locale file not found: {baseline_path}")

    baseline: ParsedLocale = load_locale_file(baseline_path, root_dir=project_root)

    locale_candidates = sorted(
        p
        for p in locales_dir.iterdir()
        if p.is_file() and p.suffix.lower() in {".json", ".yaml", ".yml"} and p.resolve() != baseline_path.resolve()
    )
    targets: list[ParsedLocale] = [
        load_locale_file(p, root_dir=project_root) for p in locale_candidates
    ]

    template_files = (
        sorted(
            p
            for p in templates_dir.iterdir()
            if p.is_file() and p.suffix.lower() in {".html", ".htm"}
        )
        if templates_dir.is_dir()
        else []
    )

    locale_defects, locale_summaries, next_id = validate_locales(
        baseline,
        targets,
        expansion_threshold=expansion_threshold,
        start_defect_index=1,
    )

    dom_defects, template_summaries, next_id = analyze_templates(
        template_files,
        root_dir=project_root,
        baseline_locale=baseline,
        target_locales=targets,
        expansion_threshold=expansion_threshold,
        start_defect_index=next_id,
    )

    deterministic_defects = [*locale_defects, *dom_defects]
    all_defects, ai_summary, _ = run_ai_qa_and_repair(
        defects=deterministic_defects,
        baseline=baseline,
        target_locales=targets,
        template_files=template_files,
        root_dir=project_root,
        requested_mode=ai_mode,
        model_override=ai_model,
        start_defect_index=next_id,
    )

    # Re-rollup per-locale and per-template counts including any AI R10 findings
    _recompute_sub_summaries(all_defects, locale_summaries, template_summaries)

    report = ParityReport(
        baseline_locale=baseline.locale,
        baseline_file=baseline.display_path,
        expansion_threshold=expansion_threshold,
        target_rtl_locales=rtl_locales or ["ar", "ur"],
        summary=build_report_summary(all_defects),
        locale_summaries=locale_summaries,
        template_summaries=template_summaries,
        ai_repair=ai_summary,
        defects=all_defects,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return report


def _recompute_sub_summaries(
    all_defects: list[Defect],
    locale_summaries: list,
    template_summaries: list,
) -> None:
    """Update defect counts in locale and template summaries after R10 findings are added."""
    loc_by_file = {ls.file: ls for ls in locale_summaries}
    tmpl_by_file = {ts.file: ts for ts in template_summaries}

    for ls in locale_summaries:
        ls.defect_count = 0
        ls.defects_by_rule.clear()
    for ts in template_summaries:
        ts.defect_count = 0
        ts.defects_by_rule.clear()

    for d in all_defects:
        f = d.location.file
        if f in loc_by_file:
            loc_by_file[f].defect_count += 1
            loc_by_file[f].defects_by_rule[d.rule_id] = loc_by_file[f].defects_by_rule.get(d.rule_id, 0) + 1
        elif f in tmpl_by_file:
            tmpl_by_file[f].defect_count += 1
            tmpl_by_file[f].defects_by_rule[d.rule_id] = tmpl_by_file[f].defects_by_rule.get(d.rule_id, 0) + 1


def _print_console_summary(report: ParityReport, output_path: Path) -> None:
    """Print an intuitive validation summary to stdout."""
    print("=" * 72)
    print("AI Localization (i18n) & RTL Layout QA Validator")
    print("=" * 72)
    print(f"Baseline        : {report.baseline_file} ({report.baseline_locale})")
    print(f"Overall Status  : {report.summary.overall_status}  (QA Score: {report.summary.qa_score}/100)")
    print(
        f"Total Defects   : {report.summary.total_defects} "
        f"(Deterministic: {report.summary.deterministic_defects}, "
        f"AI-Assisted: {report.summary.ai_assisted_defects})"
    )
    print(f"By Severity     : {report.summary.by_severity}")
    print(f"By Rule         : {report.summary.by_rule}")
    print(f"AI Repair Mode  : {report.ai_repair.mode} ({report.ai_repair.repairs_generated} repairs)")
    print("-" * 72)
    print("Locales:")
    for ls in report.locale_summaries:
        print(
            f"  - {ls.locale:<5} ({ls.format.upper():<4}, {ls.direction.upper()}) | "
            f"Parity: {ls.key_parity_pct:6.2f}% ({ls.present_keys}/{ls.total_baseline_keys}) | "
            f"Defects: {ls.defect_count:<2} | Rules: {ls.defects_by_rule}"
        )
    print("Templates:")
    for ts in report.template_summaries:
        print(
            f"  - {ts.file:<32} | lang={ts.declared_lang or 'MISSING':<7} dir={ts.declared_dir or 'MISSING':<7} | "
            f"Defects: {ts.defect_count:<2} | Rules: {ts.defects_by_rule}"
        )
    print("-" * 72)
    print(f"Report written  : {output_path}")


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate i18n locale parity (JSON/YAML) and HTML/CSS RTL layout compliance."
    )
    parser.add_argument("--fixtures-dir", type=Path, default=Path("fixtures"), help="Base fixtures directory.")
    parser.add_argument("--locales-dir", type=Path, default=None, help="Directory with locale JSON/YAML files.")
    parser.add_argument("--templates-dir", type=Path, default=None, help="Directory with HTML templates.")
    parser.add_argument("--baseline", type=str, default="en.json", help="Baseline locale filename inside locales-dir.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports/parity_report.json"),
        help="Output JSON report path.",
    )
    parser.add_argument(
        "--expansion-threshold",
        type=float,
        default=0.40,
        help="Max allowed relative string expansion before flagging R05 (default: 0.40).",
    )
    parser.add_argument(
        "--rtl-locales",
        type=str,
        default="ar,ur",
        help="Comma-separated RTL target locale codes (default: ar,ur).",
    )
    parser.add_argument(
        "--ai-mode",
        choices=("auto", "gemini", "openai", "fallback", "off"),
        default="auto",
        help="AI QA/repair mode (default: auto).",
    )
    parser.add_argument("--ai-model", type=str, default=None, help="Optional LLM model name override.")
    parser.add_argument(
        "--fail-on-defects",
        action="store_true",
        help="Exit with code 1 if any defects are detected.",
    )
    parser.add_argument(
        "--fail-on-critical",
        action="store_true",
        help="Exit with code 1 if any critical defects are detected.",
    )
    parser.add_argument("--quiet", action="store_true", help="Suppress console summary output.")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    project_root = Path.cwd()
    fixtures_dir = args.fixtures_dir if args.fixtures_dir.is_absolute() else (project_root / args.fixtures_dir)
    locales_dir = (
        (args.locales_dir if args.locales_dir.is_absolute() else (project_root / args.locales_dir))
        if args.locales_dir
        else (fixtures_dir / "locales")
    )
    templates_dir = (
        (args.templates_dir if args.templates_dir.is_absolute() else (project_root / args.templates_dir))
        if args.templates_dir
        else (fixtures_dir / "templates")
    )
    output_path = args.output if args.output.is_absolute() else (project_root / args.output)
    rtl_list = [item.strip() for item in args.rtl_locales.split(",") if item.strip()]

    report = run_validation(
        project_root=project_root,
        locales_dir=locales_dir,
        templates_dir=templates_dir,
        baseline_name=args.baseline,
        output_path=output_path,
        expansion_threshold=args.expansion_threshold,
        rtl_locales=rtl_list,
        ai_mode=args.ai_mode,
        ai_model=args.ai_model,
    )

    if not args.quiet:
        _print_console_summary(report, output_path)

    if args.fail_on_defects and report.summary.total_defects > 0:
        return 1
    if args.fail_on_critical and report.summary.by_severity.get("critical", 0) > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
