"""Unit and integration tests for AI Localization (i18n) & RTL Layout QA Validator."""

from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

import app as studio_app
import main as cli
from src.ai_repair import enforce_variable_preservation, run_ai_qa_and_repair
from src.dom_analyzer import analyze_templates
from src.exporter import (
    CSV_HEADERS,
    SEVERITY_ORDER,
    TRIAGE_CONFIRMED,
    TRIAGE_IGNORE,
    TRIAGE_REVIEW,
    apply_locale_patches,
    generate_csv_report,
    generate_html_report,
)
from src.locale_parser import analyze_placeholders, load_locale_file, validate_locales
from src.schema import DefectLocation, ParityReport
from src.simulator import run_simulations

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

    def test_fixtures_trigger_expected_locale_rules_and_strict_key_paths(self) -> None:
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
        for d in defects:
            self.assertTrue(bool(d.location.key_path))
            self.assertIn("->", d.location.canonical_target or "")

    def test_strict_location_schema_rejects_missing_key_or_selector(self) -> None:
        with self.assertRaises(ValidationError):
            DefectLocation(file="fixtures/locales/ur.json", key_path=None)
        with self.assertRaises(ValidationError):
            DefectLocation(file="fixtures/templates/dashboard.html", selector=None)


class TestDomAnalyzerAndSimulator(unittest.TestCase):
    def test_fixtures_trigger_expected_dom_rules_and_hierarchical_selectors(self) -> None:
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
            self.assertTrue(bool(d.location.selector))
            self.assertIn("->", d.location.canonical_target or "")

        self.assertEqual(by_file["login.html"], {"R06"})
        self.assertEqual(by_file["dashboard.html"], {"R07"})
        self.assertEqual(by_file["checkout.html"], {"R09"})
        self.assertEqual(by_file["profile.html"], {"R08"})

        dash_selectors = {d.location.selector for d in defects if Path(d.location.file).name == "dashboard.html"}
        self.assertTrue(any(">" in (sel or "") for sel in dash_selectors))

        checkout_defects = [d for d in defects if Path(d.location.file).name == "checkout.html"]
        self.assertTrue(any("worst_expansion" in d.metrics for d in checkout_defects))

    def test_35pct_german_expansion_and_rtl_simulation(self) -> None:
        baseline = load_locale_file(FIXTURES_DIR / "locales" / "en.json", root_dir=PROJECT_ROOT)
        de = load_locale_file(FIXTURES_DIR / "locales" / "de.json", root_dir=PROJECT_ROOT)
        ur = load_locale_file(FIXTURES_DIR / "locales" / "ur.json", root_dir=PROJECT_ROOT)

        checkout_path = FIXTURES_DIR / "templates" / "checkout.html"
        profile_path = FIXTURES_DIR / "templates" / "profile.html"

        _, sim_de, _ = run_simulations(
            template_files=[checkout_path],
            root_dir=PROJECT_ROOT,
            baseline_locale=baseline,
            target_locales=[de],
            expansion_factor=0.35,
        )
        self.assertGreater(sim_de.expansion_cases_evaluated, 0)
        self.assertGreater(sim_de.expansion_overflow_count, 0)
        self.assertTrue(any(c.overflows_at_35pct and ">" in c.selector for c in sim_de.expansion_cases))

        sim_defects, sim_rtl, _ = run_simulations(
            template_files=[profile_path],
            root_dir=PROJECT_ROOT,
            baseline_locale=baseline,
            target_locales=[ur],
            expansion_factor=0.35,
        )
        self.assertEqual(sim_rtl.rtl_locales_simulated, ["ur"])
        self.assertGreater(sim_rtl.rtl_issue_count, 0)
        self.assertTrue(any(c.unmirrored_arrows for c in sim_rtl.rtl_cases))
        self.assertEqual(len(sim_defects), 0)  # profile.html already declares lang="ur" dir="rtl"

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


class TestAIRepairGuardrailAndCLI(unittest.TestCase):
    def test_variable_preservation_guardrail_repairs_dropped_and_broken_tokens(self) -> None:
        # 100% preserved
        res_ok = enforce_variable_preservation(
            "Hello {name}, {{user}} has {count} items (%s, %d)",
            "Hallo {name}, {{user}} hat {count} Artikel (%s, %d)",
        )
        self.assertTrue(res_ok.preserved_all)
        self.assertFalse(res_ok.auto_repaired)

        # Dropped + unclosed + renamed tokens auto-repaired
        res_bad = enforce_variable_preservation(
            "Hello {name}, {{user}} has {count} items (%s, %d)",
            "ہیلو {username}، آپ کے پاس {count اشیاء ہیں %s",
        )
        self.assertTrue(res_bad.preserved_all)
        self.assertTrue(res_bad.auto_repaired)
        for tok in ("{name}", "{{user}}", "{count}", "%s", "%d"):
            self.assertIn(tok, res_bad.final_text)

    def test_fallback_mode_enriches_all_defects_and_emits_patches(self) -> None:
        baseline = load_locale_file(FIXTURES_DIR / "locales" / "en.json", root_dir=PROJECT_ROOT)
        ur = load_locale_file(FIXTURES_DIR / "locales" / "ur.json", root_dir=PROJECT_ROOT)
        defects, _, next_id = validate_locales(baseline, [ur])
        templates = sorted((FIXTURES_DIR / "templates").glob("*.html"))

        all_defects, patches, ai_summary, _ = run_ai_qa_and_repair(
            defects=defects,
            baseline=baseline,
            target_locales=[ur],
            template_files=templates,
            root_dir=PROJECT_ROOT,
            requested_mode="fallback",
            start_defect_index=next_id,
        )
        self.assertEqual(ai_summary.mode, "heuristic_fallback")
        self.assertEqual(ai_summary.variable_guardrail_passed_pct, 100.0)
        self.assertTrue(all(bool(d.suggested_fix) for d in all_defects))
        self.assertTrue(any(p.patch_type == "translation" and p.preserved_variables for p in patches))

    def test_cli_end_to_end_and_single_fixture_targeting(self) -> None:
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
            self.assertIsNotNone(parsed.simulation)
            self.assertGreater(len(parsed.patches), 0)

            # Single-fixture targeting (German + Checkout)
            de_out = Path(tmp) / "de_report.json"
            cli.main(
                [
                    "--locales",
                    str(FIXTURES_DIR / "locales" / "de.json"),
                    "--templates",
                    str(FIXTURES_DIR / "templates" / "checkout.html"),
                    "--output",
                    str(de_out),
                    "--ai-mode",
                    "fallback",
                    "--quiet",
                ]
            )
            de_parsed = ParityReport.model_validate_json(de_out.read_text(encoding="utf-8"))
            self.assertEqual(len(de_parsed.locale_summaries), 1)
            self.assertEqual(de_parsed.locale_summaries[0].locale, "de")
            self.assertEqual(len(de_parsed.template_summaries), 1)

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


class TestExporterAndStreamlitStudio(unittest.TestCase):
    def test_apply_locale_patches_respects_triage_and_preserves_nesting(self) -> None:
        report = ParityReport.model_validate_json(
            (PROJECT_ROOT / "reports" / "report_fixture_1_ur.json").read_text(encoding="utf-8")
        )
        ur_original = json.loads((FIXTURES_DIR / "locales" / "ur.json").read_text(encoding="utf-8"))

        triage_map: dict[str, str] = {}
        for d in report.defects:
            if d.location.key_path == "dashboard.sidebar.analytics":
                triage_map[d.id] = TRIAGE_IGNORE
            elif d.location.key_path == "checkout.title":
                triage_map[d.id] = TRIAGE_REVIEW
            elif d.rule_id in {"R01", "R02", "R04"}:
                triage_map[d.id] = TRIAGE_CONFIRMED
            else:
                triage_map[d.id] = TRIAGE_REVIEW

        patched = apply_locale_patches(ur_original, report.defects, triage_map)

        # Confirmed fixes applied (missing key, broken placeholder, untranslated)
        self.assertEqual(patched["auth"]["login"]["forgot_password"], "پاس ورڈ بھول گئے؟")
        self.assertEqual(patched["auth"]["login"]["subtitle"], "خوش آمدید، {user_name}")
        self.assertEqual(patched["dashboard"]["header"]["greeting"], "ہیلو {user_name}، آپ کے پاس {count} انتباہات ہیں")
        self.assertEqual(patched["checkout"]["discount"], "رعایت لاگو ہوگئی ({percent})")

        # Ignored brand term & linguist-review items remain untouched
        self.assertEqual(patched["dashboard"]["sidebar"]["analytics"], "Analytics")
        self.assertEqual(patched["checkout"]["title"], "Order Summary")

        # Original dict untouched & output is valid JSON
        self.assertNotIn("forgot_password", ur_original["auth"]["login"])
        self.assertIsInstance(json.dumps(patched, ensure_ascii=False), str)

    def test_apply_locale_patches_handles_arabic_plural_maps(self) -> None:
        report = ParityReport.model_validate_json(
            (PROJECT_ROOT / "reports" / "report_fixture_2_ar.json").read_text(encoding="utf-8")
        )
        import yaml

        ar_original = yaml.safe_load((FIXTURES_DIR / "locales" / "ar.yaml").read_text(encoding="utf-8"))
        triage_map = {d.id: TRIAGE_CONFIRMED for d in report.defects}
        patched = apply_locale_patches(ar_original, report.defects, triage_map)
        self.assertEqual(
            set(patched["cart"]["items_count"].keys()),
            {"zero", "one", "two", "few", "many", "other"},
        )

    def test_generate_csv_and_html_reports_are_severity_sorted(self) -> None:
        report = ParityReport.model_validate_json(
            (PROJECT_ROOT / "reports" / "report_fixture_1_ur.json").read_text(encoding="utf-8")
        )
        triage_map = {d.id: TRIAGE_CONFIRMED for d in report.defects}
        first_r04 = next(d for d in report.defects if d.rule_id == "R04")
        triage_map[first_r04.id] = TRIAGE_IGNORE

        csv_text = generate_csv_report(report, triage_map)
        reader = list(csv.DictReader(io.StringIO(csv_text)))
        self.assertEqual(list(reader[0].keys()), CSV_HEADERS)
        self.assertEqual(len(reader), len(report.defects))

        ranks = [SEVERITY_ORDER[row["Severity"].lower()] for row in reader]
        self.assertEqual(ranks, sorted(ranks))
        self.assertTrue(any(row["Triage Status"] == TRIAGE_IGNORE for row in reader))

        html_text = generate_html_report(report, triage_map)
        self.assertIn("<!DOCTYPE html>", html_text)
        self.assertIn("QA Score", html_text)
        self.assertIn("Intentional Brand Term (Ignore)", html_text)
        self.assertIn(first_r04.id, html_text)

    def test_studio_template_preview_helper(self) -> None:
        raw_html = (FIXTURES_DIR / "templates" / "dashboard.html").read_text(encoding="utf-8")
        ur_parsed = load_locale_file(FIXTURES_DIR / "locales" / "ur.json", root_dir=PROJECT_ROOT)
        preview = studio_app.prepare_template_preview_html(
            raw_html,
            preview_dir="rtl",
            locale_code="ur",
            parsed_entries=ur_parsed.entries,
        )
        self.assertIn('dir="rtl"', preview)
        self.assertIn('lang="ur"', preview)
        self.assertIn("جائزہ", preview)

    def test_load_raw_mapping_handles_empty_and_malformed_safely(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_json = Path(tmp) / "bad.json"
            bad_json.write_text("{broken", encoding="utf-8")
            empty_yaml = Path(tmp) / "empty.yaml"
            empty_yaml.write_text("", encoding="utf-8")
            self.assertEqual(studio_app._load_raw_mapping(bad_json), {})
            self.assertEqual(studio_app._load_raw_mapping(empty_yaml), {})


if __name__ == "__main__":
    unittest.main()
