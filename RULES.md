# Localization (i18n) & RTL Layout QA Rules Specification

This document defines the complete **10-rule QA specification** enforced by the **AI Localization (i18n) & RTL Layout QA Validator** (`R01`–`R10`). Rules `R01`–`R09` are **100% deterministic** static checks; `R10` provides **AI-assisted semantic auditing and automated repair generation** with a deterministic offline fallback mode when no LLM API key is configured.

---

## Summary Matrix

| Rule ID | Name | Layer | Mode | Default Severity | Defect Category |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **R01** | Baseline Key Parity & Value Completeness | Locale (`JSON`/`YAML`) | Deterministic | `high` / `medium` | `locale_parity` |
| **R02** | Interpolation Placeholder Integrity | Locale (`JSON`/`YAML`) | Deterministic | `critical` | `placeholder` |
| **R03** | CLDR Pluralization Completeness & Branch Consistency | Locale (`JSON`/`YAML`) | Deterministic | `high` | `pluralization` |
| **R04** | Untranslated Content & Target Script Verification | Locale (`JSON`/`YAML`) | Deterministic | `high` | `untranslated` |
| **R05** | Text Expansion Overflow Budget (`>40%`) | Locale (`JSON`/`YAML`) | Deterministic | `medium` / `high` | `text_expansion` |
| **R06** | Root Document `lang` & `dir` Attribute Compliance | DOM (`HTML`) | Deterministic | `critical` | `rtl_attributes` |
| **R07** | Logical CSS Properties (`margin-inline-*`, `text-align: start`) | DOM (`HTML`/`CSS`) | Deterministic | `high` | `non_logical_css` |
| **R08** | Mixed LTR/RTL Floats, Positioning & Bidi Isolation | DOM (`HTML`/`CSS`) | Deterministic | `high` | `directional_layout` |
| **R09** | Fixed-Width Container & Cross-Locale Overflow Risk | DOM × Locale | Deterministic | `high` | `overflow_risk` |
| **R10** | AI-Assisted Semantic Fidelity, Cultural QA & Repair | Locale & DOM | AI-Assisted (with fallback) | `medium` | `ai_semantic_qa` |

---

## Deterministic Locale Rules (`src/locale_parser.py`)

### R01 — Baseline Key Parity & Value Completeness
- **Objective**: Ensure every localized file maintains structural parity with the baseline locale (`en.json`).
- **Detection Logic**:
  1. Recursively flatten nested JSON/YAML maps into dot-delimited key paths (`section.subsection.key`).
  2. Treat nested dictionaries whose keys are exclusively CLDR plural categories (`zero`, `one`, `two`, `few`, `many`, `other`) as a single logical plural key rather than separate flat keys.
  3. Flag any baseline key absent from the target locale (`missing_key`, severity `high`).
  4. Flag any non-empty baseline key whose target value is `null`, empty (`""`), or whitespace-only (`empty_value`, severity `high`).
  5. Flag extraneous target keys absent from the baseline (`orphan_key`, severity `medium`).
- **Remediation**: Populate missing keys with localized equivalents or remove deprecated orphan keys.

### R02 — Interpolation Placeholder Integrity
- **Objective**: Prevent runtime formatting crashes and missing dynamic values caused by broken or altered placeholders.
- **Supported Placeholder Syntaxes**:
  - Single/double curly braces: `{name}`, `{{name}}`, `{0}`, `{amount:.2f}`
  - printf tokens: `%s`, `%d`, `%f`, `%(name)s`, `%1$s`
  - Dollar brace tokens: `${name}`
- **Detection Logic**:
  1. Scan target strings for malformed/unbalanced delimiters (e.g., unclosed `{user_name`, stray `}`, or mismatched `{{name}`).
  2. Extract canonical placeholder token sets from baseline and target values.
  3. Flag missing baseline placeholders, newly invented unknown placeholders, or token renames (e.g., `{user_name}` changed to `{username}`).
- **Remediation**: Restore exact baseline placeholder identifiers and balanced delimiter syntax.

### R03 — CLDR Pluralization Completeness & Branch Consistency
- **Objective**: Guarantee grammatically valid pluralization for target languages with richer plural rules (notably Arabic).
- **CLDR Cardinal Categories Enforced**:
  - **Arabic (`ar`)**: `zero`, `one`, `two`, `few`, `many`, `other`
  - **English (`en`), German (`de`), Urdu (`ur`)**: `one`, `other`
- **Detection Logic**:
  1. Whenever a baseline key is a plural map (or ICU `{var, plural, ...}` expression), verify the target locale defines a valid plural structure rather than a flat string.
  2. Verify every CLDR cardinal category required by the target language is present and non-empty.
  3. Verify every plural branch preserves the required placeholder tokens defined in the baseline plural branches (e.g., `{count}`).
- **Remediation**: Add all missing CLDR plural categories (especially `zero`, `two`, `few`, `many` for Arabic) with consistent placeholders.

### R04 — Untranslated Content & Target Script Verification
- **Objective**: Catch unlocalized English strings, developer TODO stubs, and wrong-script values shipped into target locales.
- **Detection Logic**:
  1. Flag explicit stub markers (`TODO`, `FIXME`, `TBD`, `[UNTRANSLATED]`).
  2. Flag target strings identical to the English baseline after trimming whitespace (excluding non-translatable literals such as pure numbers, URLs, emails, and standalone placeholders).
  3. For non-Latin script locales (`ur`, `ar`, `fa`, `he`, etc.), strip placeholders/URLs and flag multi-character alphabetic strings written exclusively in ASCII/Latin script instead of the expected target Unicode script range.
- **Remediation**: Replace copied English text or placeholders with native target-language translations.

### R05 — Text Expansion Overflow Budget (`>40%`)
- **Objective**: Detect verbose translations (common in German `de`) likely to clip, wrap awkwardly, or break fixed UI layouts.
- **Detection Logic**:
  1. For each baseline string with length `>= 2` characters, compute the expansion ratio:
     $$\text{expansion\_ratio} = \frac{\text{len}(\text{target}) - \text{len}(\text{baseline})}{\text{len}(\text{baseline})}$$
  2. Flag translations where $\text{expansion\_ratio} > 0.40$ (configurable via `--expansion-threshold`).
  3. Severity scales from `medium` (`>40%` and `<=75%`) to `high` (`>75%` or over-budget on short CTA/button labels `<= 20` baseline chars).
- **Remediation**: Shorten target copy using concise UI phrasing or refactor parent UI containers to grow dynamically (`R09`).

---

## Deterministic DOM & RTL Layout Rules (`src/dom_analyzer.py`)

### R06 — Root Document `lang` & `dir` Attribute Compliance
- **Objective**: Ensure screen readers, font shaping, CSS logical properties, and browser layout engines receive valid language and writing-direction metadata.
- **Detection Logic**:
  1. Verify the HTML document contains an `<html>` root tag with a non-empty BCP-47 `lang` attribute.
  2. Verify `<html>` specifies an explicit `dir` attribute (`ltr` or `rtl`), unless bound via an explicit template expression (e.g., `{{dir}}`).
  3. If `lang` maps to an RTL language (`ar`, `ur`, `he`, `fa`, `ps`, `sd`, `yi`, `dv`), require `dir="rtl"`. If `lang` is an LTR language (`en`, `de`, etc.), require `dir="ltr"`.
- **Remediation**: Set explicit `<html lang="<locale>" dir="rtl">` (or `dir="ltr"` for LTR locales).

### R07 — Logical CSS Properties (`margin-inline-*`, `text-align: start`)
- **Objective**: Eliminate hardcoded physical horizontal spacing and alignment rules that fail to mirror automatically in RTL layouts.
- **Detection Logic**:
  Inspect both `<style>` rule blocks and element `style="..."` inline attributes for:
  - `margin-left` / `margin-right` → `margin-inline-start` / `margin-inline-end`
  - `padding-left` / `padding-right` → `padding-inline-start` / `padding-inline-end`
  - `border-left*` / `border-right*` → `border-inline-start*` / `border-inline-end*`
  - `border-top-left-radius` / `border-bottom-left-radius` / `*-right-radius` → logical corner properties (`border-start-start-radius`, etc.)
  - `text-align: left` / `text-align: right` → `text-align: start` / `text-align: end`
  - Asymmetric 4-value `margin` or `padding` shorthands where right and left values differ (`margin: top right bottom left` with `right != left`).
- **Remediation**: Replace physical left/right CSS declarations with CSS Logical Properties.

### R08 — Mixed LTR/RTL Floats, Positioning & Bidi Isolation
- **Objective**: Detect directional layout collisions, un-mirrored navigation cues, and un-isolated inline bidirectional tokens.
- **Detection Logic**:
  Inspect `<style>` blocks, inline `style="..."`, and DOM nodes for:
  1. Physical floats/clears: `float: left|right` and `clear: left|right` (should be `float: inline-start|inline-end` or Flex/Grid).
  2. Physical horizontal offsets: `left: <val>` or `right: <val>` (except symmetric full-bleed `left: 0; right: 0;`) — should use `inset-inline-start` / `inset-inline-end`.
  3. Conflicting `direction: ltr` or `dir="ltr"` inside RTL ancestors on layout containers or without `<bdi>` isolation on inline tokens (emails, phone numbers, URLs).
  4. Un-mirrored directional UI glyphs or classes (`→`, `←`, `chevron-right`, `arrow-left`) inside RTL contexts without RTL transform/logical replacement.
- **Remediation**: Migrate to `inset-inline-*`, Flex/Grid logical order, `<bdi>` isolation for embedded LTR data, and RTL-aware icon mirroring.

### R09 — Fixed-Width Container & Cross-Locale Overflow Risk (`src/dom_analyzer.py` + `src/simulator.py`)
- **Objective**: Prevent button, badge, tab, and card truncation when localized text expands (including +35% simulated German expansion and >40% actual target expansion).
- **Detection Logic**:
  1. Inspect `<style>` blocks and inline `style="..."` for rigid sizing patterns:
     - Fixed pixel `width: <N>px` (especially `< 300px` on text-bearing components like buttons, cards, badges, nav items, inputs) without flexible `min-width` / `width: fit-content`.
     - Truncation traps combining `max-width` or fixed `width` with `white-space: nowrap`, `overflow: hidden`, or `text-overflow: ellipsis`.
     - Rigid `height: <N>px` combined with `overflow: hidden`, which clips multi-line wrapped translations.
  2. **+35% German Expansion & RTL Simulation (`src/simulator.py`)**: Simulates +35% character length expansion (`ceil(chars * 1.35)`) against container width budgets (`px`) and simulates Urdu/Arabic RTL script rendering (checking `dir="rtl"`, matching `lang`, un-mirrored arrows, bidi tokens, and Nastaliq/Naskh clipping risks), mapped to exact hierarchical DOM selectors (`parent > child > leaf`).
  3. **Cross-Layer Correlation**: When an element carries `data-i18n="<key>"` (or a `<style>` rule targets a class attached to a `data-i18n` element), cross-reference the key against loaded target locales (e.g., `de.json`) to surface exact expansion ratios and overflow risk metrics.
- **Remediation**: Replace rigid `width` with `min-width` + `max-width: 100%`, allow `white-space: normal`, use `padding-inline`, and avoid fixed `height` with `overflow: hidden` on text blocks.

---

## AI-Assisted Quality & Repair Rule (`src/ai_repair.py`)

### R10 — AI-Assisted Semantic Fidelity, Cultural QA & Automated Repair
- **Objective**: Draft context-aware, tone-constrained UI translations (`"concise, polite UI microcopy"`), catch subtle linguistic/cultural/bidi defects, enforce a strict **100% interpolation variable-preservation guardrail**, and attach structured `before` → `after` patch snippets across all reported defects.
- **Strict Variable-Preservation Guardrail**:
  - Extracts all baseline interpolation tokens (`{name}`, `{{user}}`, `{count}`, `%s`, `%d`, `%(name)s`, `${var}`) and guarantees 100% of them remain syntactically valid and intact in every drafted translation (auto-repairing unclosed/renamed/dropped tokens or falling back deterministically).
- **Execution Modes**:
  1. **Live LLM Mode (`gemini` or `openai`)**: Activated automatically when `GEMINI_API_KEY` / `GOOGLE_API_KEY` (via `google-genai`) or `OPENAI_API_KEY` (via `openai`) is present. Evaluates sample translations and template snippets with tone and UI context constraints and passes all drafts through the variable-preservation guardrail.
  2. **Clean Fallback / Mock Mode (`heuristic_fallback`)**: Activated automatically when no API key is configured (or if `--ai-mode fallback` is selected / an API call fails). Performs deterministic semantic & bidi punctuation checks and generates variable-safe translation patches and logical RTL CSS patches for all `R01`–`R09` defects.
- **Output Contract**: Every generated patch populates `suggested_fix`, `repair_confidence`, `repair_mode` (`"llm"` or `"heuristic_fallback"`), `location.canonical_target`, and structured `PatchSnippet` entries in the JSON report.
