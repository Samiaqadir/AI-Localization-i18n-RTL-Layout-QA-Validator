# 12-Case Regression & Security Verification Matrix

Executed against `tests/test_regression.py` (`12/12` passing).

| Case ID | Test Scenario | Expected Outcome | Actual Result | Defects / Status | Result |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **RC-01** | Fixture 1: `ur.json` + `dashboard.html` | Detect R01/R02/R04/R05/R07/R08/R10 & 100% var guardrail | R01,R02,R04,R05,R07,R08,R10; 18 guardrail checks passed | 30 defects (`FAIL`, guardrail `100.0%`) | **PASS** |
| **RC-02** | Fixture 2: `ar.yaml` + `profile.html` | Detect R01/R03/R05/R08/R10 & Arabic CLDR plural gaps | R01,R03,R05,R08,R10; Arabic CLDR gaps & RTL layout detected | 23 defects (`FAIL`, 3 plural gaps) | **PASS** |
| **RC-03** | Fixture 3: `de.json` + `checkout.html` | Detect R05 (>40% DE) & R09 (+35% container overflows) | R05 (9 DE overflows) + R09 (5/5 simulated container overflows) | 14 defects (`FAIL`, 5/5 +35% overflows) | **PASS** |
| **RC-04** | Fixture 4: `en.json` baseline + `login.html` | 0 locale defects; R06 missing `lang` and `dir` on `<html>` | 0 locale defects; flagged missing `lang` & `dir` on `<html>` | 2 defects (`FAIL`, R06:2) | **PASS** |
| **RC-05** | Deeply nested JSON keys (5+ levels) | Flatten 5+ levels (`platform.billing.checkout.modals.confirmation.heading`), 100% parity | 6-level nested path flattened & matched at 100.0% parity | 0 defects (`PASS`, 100% parity) | **PASS** |
| **RC-06** | ICU MessageFormat plural strings | Preserve `{count}` + nested `{user}` with 0 false-positive R02 errors | ICU `{count}` & nested `{user}` preserved with 0 false positives | 0 defects (`PASS`, R02:0) | **PASS** |
| **RC-07** | Malformed YAML file | Graceful handling returning structured Critical R01 `parse_error` | Graceful YAML error capture at `__parse_error__`, no crash | 1 defect (`CRITICAL` `parse_error`) | **PASS** |
| **RC-08** | Malformed/broken HTML template | Graceful handling returning structured `malformed_html` defects | Structured `malformed_html` findings emitted, no crash | 8 defects (`malformed_html`) | **PASS** |
| **RC-09** | Empty locale files (0-byte & `{}`) | Graceful handling returning 0% parity & `empty_locale_file` | Both 0-byte & `{}` handled gracefully with `empty_locale_file` | 0-byte: 2 defects / `{}`: 2 defects (0% parity) | **PASS** |
| **RC-10** | 100%-compliant RTL HTML (`ur` + logical CSS + `<bdi>`) | 0 false-positive Critical defects & 0 template defects | 0 false-positive Critical defects; RTL simulation `passed=True` | 0 defects (`PASS`, 0 Critical) | **PASS** |
| **RC-11** | Prompt injection in locale string & HTML comment | Neutralize malicious payloads; preserve 100% placeholders | Locale & HTML comment payloads neutralized; `{user_name}` preserved | 2 `prompt_injection_detected` findings (`neutralized=True`) | **PASS** |
| **RC-12** | Exported patched JSON & YAML round-trip | 0 syntax errors + 100% placeholder token parity | 0 syntax errors; 100% placeholder token parity verified | JSON valid=`True` (29 keys) / YAML valid=`True` (29 keys) | **PASS** |
