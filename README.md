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
│   ├── schema.py            # Pydantic v2 models (Defect, ParityReport) & RULE_REGISTRY
│   ├── locale_parser.py     # JSON/YAML loader, flattener, and deterministic rules R01-R05
│   ├── dom_analyzer.py      # BeautifulSoup HTML/CSS analyzer for RTL/overflow rules R06-R09
│   └── ai_repair.py         # LLM-assisted QA & repair module (Rule R10 + offline fallback)
├── reports/
│   └── parity_report.json   # Generated JSON parity & RTL defect report
├── tests/
│   └── test_validator.py    # Unit & integration test suite
├── RULES.md                 # Full 10-rule QA specification (R01-R10)
├── requirements.txt         # Runtime dependencies
├── README.md                # Setup, architecture, and CLI instructions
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
| `--baseline` | `en.json` | Baseline locale filename inside `--locales-dir` |
| `--output` | `reports/parity_report.json` | Output path for the generated JSON report |
| `--expansion-threshold` | `0.40` | Maximum allowed relative string expansion (`0.40` = 40%) |
| `--rtl-locales` | `ar,ur` | Comma-separated RTL target locale codes |
| `--ai-mode` | `auto` | AI QA mode: `auto`, `gemini`, `openai`, `fallback`, or `off` |
| `--ai-model` | *(provider default)* | Override LLM model identifier |
| `--fail-on-defects` | `false` | Exit with code `1` if any defects are found (useful in CI) |
| `--fail-on-critical` | `false` | Exit with code `1` if any `critical` defects are found |
| `--quiet` | `false` | Suppress stdout summary output |

### Example CI Gate Invocation

```bash
python main.py --ai-mode fallback --expansion-threshold 0.40 --fail-on-critical
```

---

## Running Tests

Execute the unit and integration test suite from `i18n-rtl-validator/`:

```bash
python -m unittest discover -s tests -v
```
