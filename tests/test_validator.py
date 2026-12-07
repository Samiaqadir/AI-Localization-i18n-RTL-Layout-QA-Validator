"""Unit and integration tests for AI Localization (i18n) & RTL Layout QA Validator."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import main as cli
from src.ai_repair import run_ai_qa_and_repair
from src.dom_analyzer import analyze_templates
from src.locale_parser import analyze_placeholders, load_locale_file, validate_locales
from src.schema import ParityReport

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = PROJECT_ROOT / "fixtures"


class TestLocaleParser(unittest.TestCase):
    def test_baseline_against_itself_has_zero_defects(self) -> None:
        baseline = load_locale_file(FIXTURES_DIR / "locales" / "en.json", root_dir=PROJECT_ROOT)
        defects, summaries, _ = validate_locales(baseline, [baseline])
        self.assertEqual(len(defects), 0)
        self.assertEqual(summaries[0].key_parity_pct, 100.0)

    def test_placeholder_extraction_handles_percent_literals_and_unclosed_braces(self) -> None:
        tokens_ok, errs_ok = analyze_placeholders("Discount applied: {percent}% on {total}")
        self.assertEqual(tokens_ok, ["{percent}", "{total}"])
        self.assertEqual(errs_ok, [])

        tokens_bad, errs_bad = analyze_placeholders("Hello {user_name}, {count alerts")
        self.assertEqual(tokens_bad, ["{user_name}"])
        self.assertTrue(len(errs_bad) >= 1)

    def test_fixtures_trigger_expected_locale_rules(self) -> None:
        baseline = load_locale_file(FIXTURES_DIR / "locales" / "en.json", root_dir=PROJECT_ROOT)
        ur = load_locale_file(FIXTURES_DIR / "locales" / "ur.json", root_dir=PROJECT_ROOT)
        ar = load_locale_file(FIXTURES_DIR / "locales" / "ar.yaml", root_dir=PROJECT_ROOT)
        de = load_locale_file(FIXTURES_DIR / "locales" / "de.json", root_dir=PROJECT_ROOT)

        defects, _, _ = validate_locales(baseline, [ur, ar, de], expansion_threshold=0.40)

        ur_rules = {d.rule_id for d in defects if d.location.locale == "ur"}
        ar_rules = {d.rule_id for d in defects if d.location.locale == "ar"}
        de_rules = {d.rule_id for d in defects if d.location.locale == "de"}

        self.assertTrue({"R01", "R02", "R04"}.issubset(ur_rules))
        self.assertTrue({"R01", "R03"}.issubset(ar_rules))
        self.assertEqual(de_rules, {"R05"})


class TestDomAnalyzer(unittest.TestCase):
    def test_fixtures_trigger_expected_dom_rules(self) -> None:
        baseline = load_locale_file(FIXTURES_DIR / "locales" / "en.json", root_dir=PROJECT_ROOT)
        de = load_locale_file(FIXTURES_DIR / "locales" / "de.json", root_dir=PROJECT_ROOT)
        templates = sorted((FIXTURES_DIR / "templates").glob("*.html"))

        defects, _, _ = analyze_templates(
            templates,
            root_dir=PROJECT_ROOT,
            baseline_locale=baseline,
            target_locales=[de],
            expansion_threshold=0.40,
        )

        by_file: dict[str, set[str]] = {}
        for d in defects:
            by_file.setdefault(Path(d.location.file).name, set()).add(d.rule_id)

        self.assertEqual(by_file["login.html"], {"R06"})
        self.assertEqual(by_file["dashboard.html"], {"R07"})
        self.assertEqual(by_file["checkout.html"], {"R09"})
        self.assertEqual(by_file["profile.html"], {"R08"})

        # Verify checkout.html cross-references German >40% expansion
        checkout_defects = [d for d in defects if Path(d.location.file).name == "checkout.html"]
        self.assertTrue(any("worst_expansion" in d.metrics for d in checkout_defects))

    def test_clean_rtl_template_produces_zero_defects(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clean_html = Path(tmp) / "clean.html"
            clean_html.write_text(
                """<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <style>
    .card { margin-inline-start: 16px; text-align: start; min-width: 120px; }
  </style>
</head>
<body>
  <main class="card"><h1 data-i18n="checkout.title">Order Summary</h1></main>
</body>
</html>""",
                encoding="utf-8",
            )
            defects, _, _ = analyze_templates([clean_html], root_dir=Path(tmp))
            self.assertEqual(defects, [])


class TestAIRepairAndCLI(unittest.TestCase):
    def test_fallback_mode_enriches_all_defects(self) -> None:
        baseline = load_locale_file(FIXTURES_DIR / "locales" / "en.json", root_dir=PROJECT_ROOT)
        ur = load_locale_file(FIXTURES_DIR / "locales" / "ur.json", root_dir=PROJECT_ROOT)
        defects, _, next_id = validate_locales(baseline, [ur])
        templates = sorted((FIXTURES_DIR / "templates").glob("*.html"))

        all_defects, ai_summary, _ = run_ai_qa_and_repair(
            defects=defects,
            baseline=baseline,
            target_locales=[ur],
            template_files=templates,
            root_dir=PROJECT_ROOT,
            requested_mode="fallback",
            start_defect_index=next_id,
        )
        self.assertEqual(ai_summary.mode, "heuristic_fallback")
        self.assertTrue(all(bool(d.suggested_fix) for d in all_defects))

    def test_cli_end_to_end_and_report_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "parity_report.json"
            exit_zero = cli.main(
                [
                    "--fixtures-dir",
                    str(FIXTURES_DIR),
                    "--output",
                    str(out_file),
                    "--ai-mode",
                    "fallback",
                    "--quiet",
                ]
            )
            self.assertEqual(exit_zero, 0)
            self.assertTrue(out_file.is_file())
            parsed = ParityReport.model_validate_json(out_file.read_text(encoding="utf-8"))
            self.assertEqual(parsed.summary.overall_status, "FAIL")
            self.assertEqual(len(parsed.summary.by_rule), 10)
            self.assertGreater(parsed.summary.qa_score, 0.0)

            exit_fail = cli.main(
                [
                    "--fixtures-dir",
                    str(FIXTURES_DIR),
                    "--output",
                    str(out_file),
                    "--ai-mode",
                    "fallback",
                    "--fail-on-defects",
                    "--quiet",
                ]
            )
            self.assertEqual(exit_fail, 1)


if __name__ == "__main__":
    unittest.main()
