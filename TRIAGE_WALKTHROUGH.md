# Localization & RTL QA Triage Walkthrough

This guide walks through the end-to-end **Audit → Inspect → Triage → Export** workflow in the **Streamlit i18n QA Studio** (`app.py`) and export engine (`src/exporter.py`).

---

## 1. Launch the i18n QA Studio UI

From `i18n-rtl-validator/`:

```bash
streamlit run app.py
```

In the left sidebar:
1. Choose **Load Built-in Fixtures** (or **Upload Custom Files** to audit your own `en.json`, target `.json`/`.yaml`, and `.html` template).
2. Select a **Target Language** (`ur`, `ar`, or `de`) and matching **HTML Template Fixture** (`dashboard.html`, `profile.html`, `checkout.html`, or `login.html`).
3. Toggle **LTR vs. RTL Preview** (`dir="rtl"` vs `dir="ltr"`) and optionally check **Enable +35% German Expansion Simulation**.
4. Click **Run QA Audit** to compute the live `ParityReport` across rules `R01`–`R10`.

---

## 2. Inspect Defects & Live RTL Preview

1. **Top KPI Parity Score Card**: Displays the overall `QA Score` (`/100`), `Total Defects`, live triage counts (`Confirmed Bugs`, `Ignored Brand Terms`, `Needs Linguist Review`), and `Variable Guardrail` pass rate (`100.0%`).
2. **Live Template Preview**: Renders the selected HTML template inside an isolated preview iframe reflecting `dir="rtl"` / `dir="ltr"` and hydrated `data-i18n` copy so layout mirroring or text clipping is visible immediately.
3. **Severity & Category Filter Bar**: Filter the queue by **Severity** (`Critical`, `High`, `Medium`, `Low`), **Category** (`Key Parity`, `Placeholder`, `RTL Layout`, `Overflow`, etc.), and **Triage Status**.
4. **Side-by-Side Patch Inspector**: Each defect expander shows:
   - Exact `canonical_target` (e.g., `ur.json -> dashboard.header.greeting` or `dashboard.html -> div.dashboard-shell > main.content-area`).
   - **Before** (broken string / physical CSS) on the left and **After** (variable-preserved translation / CSS logical property fix) on the right in copyable `st.code` blocks.

---

## 3. Perform Human QA Triage

Under each defect's side-by-side inspector, assign a review status persisted in `st.session_state`:

| Triage Status | When to Choose | Export Behavior (`apply_locale_patches`) |
| :--- | :--- | :--- |
| **`Confirmed Bug`** | Verified missing key, broken placeholder (`{count}`, `{user_name}`), untranslated stub, or RTL CSS defect. | Translation patch is **applied** to the exported `patched_<locale>.json`. |
| **`Intentional Brand Term (Ignore)`** | English term is intentionally kept untranslated (e.g., `"Analytics"` feature label or brand name). | **Skipped** during patching; original value stays untouched. |
| **`Needs Native Linguist Review`** | Verbose phrasing (`R05` expansion >40%) or bidi ordering edge case (`R10`) requiring human copywriting sign-off. | **Skipped** in JSON patching; flagged in CSV/HTML audit reports for linguist follow-up. |

---

## 4. Export Patched & Prioritized Artifacts

Use the **One-Click Export Bar** at the bottom of the Studio:

1. **Patched Locale JSON (`patched_<locale>.json`)**:
   - Generated via `src.exporter.apply_locale_patches(target_data, defects, triage_map)`.
   - Only `Confirmed Bug` entries are patched; nested JSON structure and ignored/review-pending keys are preserved cleanly.
2. **Prioritized Audit Report (`localization_qa_report_<locale>.html`)**:
   - Generated via `src.exporter.generate_html_report(report, triage_map)`.
   - Self-contained executive dashboard sorted `Critical → High → Medium → Low` with KPI summary, triage badges, and Before/After blocks.
3. **Prioritized Audit Report (`localization_qa_report_<locale>.csv`)**:
   - Generated via `src.exporter.generate_csv_report(report, triage_map)`.
   - Sorted `Critical → High → Medium → Low` with columns: `Defect ID, Severity, Category, Rule ID, Locale, Location, Triage Status, Current Value, Suggested Fix`.

### Pre-Generated Sample Exports (`reports/exports/`)
Running Fixture 1 (`ur.json` + `dashboard.html`, `30` total defects) with `21` `Confirmed Bug`, `1` `Intentional Brand Term (Ignore)` (`dashboard.sidebar.analytics`), and `8` `Needs Native Linguist Review` (`R05`/`R10`) produces:
- [patched_ur.json](reports/exports/patched_ur.json)
- [localization_qa_report_ur.html](reports/exports/localization_qa_report_ur.html)
- [localization_qa_report_ur.csv](reports/exports/localization_qa_report_ur.csv)
