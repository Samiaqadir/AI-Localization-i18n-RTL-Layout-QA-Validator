# Known Issues & Architectural Limitations

This document records the current scope boundaries of the **AI Localization (i18n) & RTL Layout QA Validator** (`v2.0` static + AI-assisted analyzer), practical workarounds, and planned future capabilities.

---

## 1. Unsupported Runtime & Dynamic JavaScript Patterns

Because `src/dom_analyzer.py` and `src/simulator.py` use static HTML/CSS parsing (`BeautifulSoup4` + CSS rule scanning) without executing a headless JavaScript engine, the following dynamic patterns are **not statically resolved**:

| Area | Unsupported Pattern | Impact |
| :--- | :--- | :--- |
| **Runtime JS i18n Libraries** | `i18next.t('key')`, `useTranslation()`, `react-intl` (`<FormattedMessage id="..."/>`), and `vue-i18n` (`$t('key')`) inside `.js`/`.jsx`/`.ts`/`.tsx`/`.vue` bundles | Validator inspects `data-i18n` attributes and static text in compiled/rendered HTML; JSX/Vue AST expressions are not parsed directly. |
| **Dynamically Hydrated SPA Copy** | Client-side templates rendered exclusively after `fetch()` / Redux state updates (e.g., empty `<div id="root"></div>` SPA shells) | `R08`, `R09`, and `R10` see only the initial HTML shell unless hydrated HTML is supplied. |
| **CSS-in-JS & Computed Styles** | Runtime styled-components (`styled.div`), Emotion, Tailwind dynamic utility classes compiled at build time (`ml-4`, `text-left`), or inline JS `element.style.marginLeft` | Non-logical rules defined outside `<style>` tags or static inline `style=""` attributes (such as external `.css` bundles or runtime CSS-in-JS) are not evaluated directly. |
| **Dynamic `dir` / `lang` Binding** | Client-side `document.documentElement.dir = isRtl ? 'rtl' : 'ltr'` executed in JS on mount | If the static HTML template omits `dir` and `lang` without a template expression like `dir="{{dir}}"`, `R06` conservatively flags missing root attributes. |

---

## 2. Recommended Workarounds

1. **Snapshot / SSR HTML Export for SPAs**:
   - Export server-side rendered (SSR) or Playwright-rendered DOM snapshots (`page.content()`) into `fixtures/templates/` (including computed `<style>` blocks) and run `main.py` against those snapshots.
2. **Add `data-i18n` Attributes in Rendered Test Builds**:
   - Emit `data-i18n="<key>"` attributes in QA/staging builds so `dom_analyzer.py` and `simulator.py` can cross-reference container widths directly against `de.json`, `ar.yaml`, and `ur.json`.
3. **Pre-Inline External CSS or Compiled Stylesheets**:
   - For Tailwind/CSS-module builds, inline critical component styles or validate the rendered HTML output after build-time CSS compilation.

---

## 3. Roadmap (Future Enhancements)

- **Headless Playwright Computed-Style & Runtime Audit**: Measure true `getBoundingClientRect()` bounding-box collisions and `getComputedStyle()` physical properties across live React/Vue SPAs.
- **AST Extractors for `react-intl`, `i18next`, and `vue-i18n`**: Direct TypeScript/JSX/SFC key extraction and Tailwind physical-class linting (`ml-*` → `ms-*`, `pl-*` → `ps-*`, `text-left` → `text-start`).
- **Auto-PR / Patch Application CLI**: Optional `--write-patches` flag to write validated JSON/YAML/CSS fixes directly back to disk with interactive diff review.
