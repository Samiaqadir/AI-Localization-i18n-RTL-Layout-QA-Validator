# AI Localization (i18n) & RTL Layout QA Validator

A deterministic + AI-assisted localization (`JSON`/`YAML`) and Right-to-Left (`RTL`) HTML/CSS layout quality assurance validator built with Python, **Pydantic v2**, **PyYAML**, **BeautifulSoup4**, and **Google Gemini (`google-genai`)** / **OpenAI** (with an automatic offline heuristic fallback mode).

---

## Architecture

```text
i18n-rtl-validator/
├── fixtures/
│   ├── locales/
│   │   ├── en.json          # Clean baseline reference
│   │   ├── ur.json          # Urdu: missing keys, broken placeholders, untranslated text
│   │   ├── ar.yaml          # Arabic: CLDR pluralization mismatches & missing keys
│   │   └── de.json          # German: >40% string expansion overflow cases
│   └── templates/
│       ├── login.html       # Missing dir="rtl" and lang attributes
│       ├── dashboard.html   # Non-logical CSS (margin-left, padding-right, text-align: left)
│       ├── checkout.html    # Fixed-width buttons/cards correlated with German overflow
│       └── profile.html     # Mixed LTR/RTL floats, left/right offsets, bidi & arrow issues
├── src/
│   ├── __init__.py
│   ├── schema.py            # Pydantic v2 models (Defect, PatchSnippet, SimulationSummary, ParityReport)
│   ├── locale_parser.py     # JSON/YAML loader, flattener, and deterministic rules R01-R05
│   ├── dom_analyzer.py      # BeautifulSoup HTML/CSS analyzer with hierarchical DOM selectors (R06-R09)
│   ├── simulator.py         # +35% German expansion & Urdu/Arabic RTL script simulation engine
│   ├── ai_repair.py         # Context/tone-aware LLM QA, variable guardrail & patch generator (R10)
│   └── exporter.py          # JSON locale patcher + prioritized HTML/CSV audit report exporter
├── reports/
│   ├── parity_report.json       # Full multi-fixture JSON parity & RTL defect report
│   ├── report_fixture_1_ur.json # Fixture 1: Urdu (ur.json) + RTL Dashboard
│   ├── report_fixture_2_ar.json # Fixture 2: Arabic (ar.yaml) + RTL Profile
│   ├── report_fixture_3_de.json # Fixture 3: German (de.json) + Checkout +35% Expansion
│   ├── audit_execution.log        # Verbose audit execution log across the 3 fixtures
│   ├── patches_summary.md         # Extracted RTL CSS & variable-preserved translation patches
│   ├── regression_matrix.md       # 12-case Phase 4 regression results matrix
│   ├── security_injection_proof.md# Prompt-injection sanitization & neutralization proof
│   ├── security_injection_proof.json# Structured JSON security verification output
│   └── exports/                   # Sample Phase 3 exports (patched JSON, HTML, CSV)
├── tests/
│   ├── test_validator.py          # Unit & integration test suite
│   └── test_regression.py         # 12-case regression & prompt-injection test suite
├── RULES.md                 # Full 10-rule QA specification (R01-R10)
├── TRIAGE_WALKTHROUGH.md    # End-to-end Audit -> Inspect -> Triage -> Export guide
├── KNOWN_ISSUES.md          # Unsupported runtime JS/CSS-in-JS limitations & roadmap
├── requirements.txt         # Runtime dependencies
├── README.md                # Setup, architecture, and CLI instructions
├── app.py                   # Interactive Streamlit i18n QA Studio UI
└── main.py                  # CLI entry point
```

### Core Pipeline
1. **Locale Parity & Integrity (`src/locale_parser.py`, Rules `R01`–`R05`)**:
   - Loads `.json` and `.yaml`/`.yml` locale files and flattens nested hierarchies while preserving CLDR plural groups (`zero`, `one`, `two`, `few`, `many`, `other`) as single logical plural entries.
   - Detects missing/empty/orphan keys (`R01`), unbalanced or mismatched placeholders (`R02`), incomplete CLDR plural forms such as Arabic 6-category rules (`R03`), untranslated baseline strings / `TODO` stubs / Latin text in non-Latin RTL locales (`R04`), and `>40%` string expansion overflow (`R05`).
2. **HTML/CSS RTL & Overflow Analysis (`src/dom_analyzer.py`, Rules `R06`–`R09`)**:
   - Parses `<style>` blocks and inline `style="..."` declarations with line-accurate tracking via BeautifulSoup.
   - Validates root `<html>` `lang` & `dir` compliance (`R06`), physical left/right CSS properties (`R07`), `float`/`left`/`right`/forced `direction: ltr`/un-isolated bidi tokens/un-mirrored directional glyphs (`R08`), and rigid fixed-width containers cross-referenced via `data-i18n` against localized string expansion (`R09`).
3. **AI-Assisted Semantic QA & Repair (`src/ai_repair.py`, Rule `R10`)**:
   - Uses `GEMINI_API_KEY` / `GOOGLE_API_KEY` (via `google-genai`) or `OPENAI_API_KEY` (via `openai`) when available to perform semantic/cultural audits and synthesize repair patches.
   - Automatically degrades to a clean deterministic `heuristic_fallback` mode when no API key is configured, ensuring repeatable offline CI runs with actionable `suggested_fix` patches for every defect.
4. **Structured Reporting (`src/schema.py`, `main.py`)**:
   - Emits a schema-validated `ParityReport` JSON file at `reports/parity_report.json`.

See [RULES.md](RULES.md) for the complete specification of all 10 rules (`R01`–`R10`).

---

## Setup

### 1. Create a virtual environment & install dependencies

```bash
cd i18n-rtl-validator
python -m venv .venv
```

Activate the virtual environment:
- **Windows PowerShell**: `.venv\Scripts\Activate.ps1`
- **macOS / Linux**: `source .venv/bin/activate`

Install packages:
```bash
pip install -r requirements.txt
```

### 2. (Optional) Enable Live LLM Auditing & Repair
By default, the validator runs cleanly offline using `heuristic_fallback` mode. To enable live LLM QA and repair generation, set an API key:

```powershell
# Google Gemini (supported out of the box via google-genai)
$env:GEMINI_API_KEY="your-gemini-api-key"

# Or OpenAI (after installing openai)
$env:OPENAI_API_KEY="your-openai-api-key"
```

---

## CLI Usage

Run all checks against the default `fixtures/` directory and write `reports/parity_report.json`:

```bash
python main.py
```

### Common CLI Flags

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--fixtures-dir` | `fixtures` | Base directory containing `locales/` and `templates/` |
| `--locales-dir` | `<fixtures-dir>/locales` | Custom directory of `.json` / `.yaml` locale files |
| `--templates-dir` | `<fixtures-dir>/templates` | Custom directory of `.html` templates |
| `--locales` | *(all in locales-dir)* | Explicit locale file(s) to audit |
| `--templates` | *(all in templates-dir)* | Explicit HTML template file(s) to audit |
| `--baseline` | `en.json` | Baseline locale filename inside `--locales-dir` |
| `--output` | `reports/parity_report.json` | Output path for the generated JSON report |
| `--patches-out` | *(none)* | Optional Markdown output file for patch snippets |
| `--expansion-threshold` | `0.40` | Maximum allowed relative string expansion (`0.40` = 40%) |
| `--sim-expansion` | `0.35` | Simulated expansion ratio for layout stress testing (`0.35` = +35%) |
| `--rtl-locales` | `ar,ur` | Comma-separated RTL target locale codes |
| `--ai-mode` | `auto` | AI QA mode: `auto`, `gemini`, `openai`, `fallback`, or `off` |
| `--ai-model` | *(provider default)* | Override LLM model identifier |
| `--tone` | `concise, polite UI microcopy` | Tone constraint for AI/heuristic localization drafting |
| `--verbose` | `false` | Print detailed rule-by-rule, guardrail, and simulation logs |
| `--fail-on-defects` | `false` | Exit with code `1` if any defects are found (useful in CI) |
| `--fail-on-critical` | `false` | Exit with code `1` if any `critical` defects are found |
| `--quiet` | `false` | Suppress stdout summary output |

### Example Fixture Audits

```bash
# Fixture 1: Urdu + RTL Dashboard
python main.py --locales fixtures/locales/ur.json --templates fixtures/templates/dashboard.html --output reports/report_fixture_1_ur.json --verbose

# Fixture 2: Arabic + RTL Profile
python main.py --locales fixtures/locales/ar.yaml --templates fixtures/templates/profile.html --output reports/report_fixture_2_ar.json --verbose

# Fixture 3: German + Checkout +35% Expansion
python main.py --locales fixtures/locales/de.json --templates fixtures/templates/checkout.html --output reports/report_fixture_3_de.json --verbose
```

### Example CI Gate Invocation

```bash
python main.py --ai-mode fallback --expansion-threshold 0.40 --fail-on-critical
```

---

## Interactive Streamlit i18n QA Studio UI

Launch the interactive **i18n QA Studio** in your browser:

```bash
streamlit run app.py
```

Key Studio capabilities:
- **Built-in Fixtures or Custom Uploads**: Load `en.json` + `ur.json`/`ar.yaml`/`de.json` + HTML templates in one click or upload custom files.
- **Live LTR/RTL Preview & +35% Simulation**: Toggle `dir="rtl"` vs `dir="ltr"` and `+35%` German expansion stress preview in an embedded HTML preview frame.
- **Side-by-Side Patch Inspector & Human QA Triage**: Inspect copyable `Before` / `After` diffs and triage defects (`Confirmed Bug`, `Intentional Brand Term (Ignore)`, `Needs Native Linguist Review`) with live KPI rollups.
- **One-Click Exports**: Download patched locale JSON (`patched_<locale>.json`) and prioritized HTML/CSV audit reports (`localization_qa_report_<locale>.html` / `.csv`).

See [TRIAGE_WALKTHROUGH.md](TRIAGE_WALKTHROUGH.md) for a step-by-step triage walkthrough.

---

## Hardening, Security & Regression Evidence

- **12-Case Regression Suite**: [tests/test_regression.py](tests/test_regression.py) — Covers Fixtures 1–4, 5+ level nested JSON, ICU MessageFormat plurals, malformed YAML/HTML, empty locale files (`{}` / 0-byte), 100%-compliant RTL HTML (`0` false-positive Critical defects), prompt injection neutralization, and JSON/YAML export round-trips.
- **Regression Matrix**: [reports/regression_matrix.md](reports/regression_matrix.md)
- **Prompt Injection Defense & Proof**: [reports/security_injection_proof.md](reports/security_injection_proof.md) ([JSON](reports/security_injection_proof.json)) — Verifies input sanitization (`sanitize_untrusted_input`), XML data-fencing (`build_isolated_prompt`), and post-generation output rejection (`validate_llm_output`) in [src/ai_repair.py](src/ai_repair.py).
- **Known Limitations**: [KNOWN_ISSUES.md](KNOWN_ISSUES.md) — Documents runtime JS i18n libraries, dynamically hydrated SPAs, CSS-in-JS, and recommended workarounds.

---

## Running Tests

Execute the full unit and regression test suite from `i18n-rtl-validator/`:

```bash
python -m unittest discover -s tests -v
```
