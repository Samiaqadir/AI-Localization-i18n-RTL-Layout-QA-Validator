"""Self-contained HTML/CSS/JS dashboard for the i18n & RTL Layout QA Validator."""

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>AI Localization (i18n) &amp; RTL Layout QA Validator</title>
  <style>
    :root {
      --bg: #f8fafc;
      --surface: #ffffff;
      --surface-muted: #f1f5f9;
      --border: #e2e8f0;
      --text: #0f172a;
      --text-muted: #475569;
      --primary: #2563eb;
      --primary-hover: #1d4ed8;
      --critical: #dc2626;
      --critical-bg: #fef2f2;
      --high: #ea580c;
      --high-bg: #fff7ed;
      --medium: #d97706;
      --medium-bg: #fffbeb;
      --low: #0284c7;
      --low-bg: #f0f9ff;
      --pass: #16a34a;
      --pass-bg: #f0fdf4;
      --radius: 10px;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    .container {
      max-width: 1360px;
      margin: 0 auto;
      padding: 24px 20px 48px;
    }
    header.topbar {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 18px 22px;
      margin-bottom: 20px;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    .brand h1 {
      margin: 0;
      font-size: 1.35rem;
      font-weight: 700;
      letter-spacing: -0.01em;
    }
    .brand p {
      margin: 4px 0 0;
      color: var(--text-muted);
      font-size: 0.875rem;
    }
    .controls {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 12px;
    }
    .control-group {
      display: flex;
      align-items: center;
      gap: 6px;
      font-size: 0.85rem;
      color: var(--text-muted);
      background: var(--surface-muted);
      padding: 6px 10px;
      border-radius: 8px;
      border: 1px solid var(--border);
    }
    .control-group input[type="number"],
    .control-group select {
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 4px 8px;
      font-size: 0.85rem;
      background: var(--surface);
      color: var(--text);
    }
    button.btn-primary {
      background: var(--primary);
      color: #fff;
      border: none;
      border-radius: 8px;
      padding: 9px 16px;
      font-size: 0.875rem;
      font-weight: 600;
      cursor: pointer;
      transition: background 0.15s ease;
    }
    button.btn-primary:hover { background: var(--primary-hover); }
    button.btn-primary:disabled { opacity: 0.6; cursor: wait; }
    button.btn-secondary {
      background: var(--surface);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 5px 10px;
      font-size: 0.8rem;
      font-weight: 500;
      cursor: pointer;
    }
    button.btn-secondary:hover { background: var(--surface-muted); }

    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 14px;
      margin-bottom: 20px;
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 16px 18px;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    }
    .kpi-label {
      font-size: 0.78rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--text-muted);
      font-weight: 600;
    }
    .kpi-value {
      font-size: 1.7rem;
      font-weight: 700;
      margin: 6px 0 4px;
      display: flex;
      align-items: baseline;
      gap: 8px;
    }
    .kpi-sub {
      font-size: 0.82rem;
      color: var(--text-muted);
    }
    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }
    .badge-fail, .sev-critical { background: var(--critical-bg); color: var(--critical); border: 1px solid #fecaca; }
    .sev-high { background: var(--high-bg); color: var(--high); border: 1px solid #fed7aa; }
    .badge-warn, .sev-medium { background: var(--medium-bg); color: var(--medium); border: 1px solid #fde68a; }
    .sev-low, .sev-info { background: var(--low-bg); color: var(--low); border: 1px solid #bae6fd; }
    .badge-pass { background: var(--pass-bg); color: var(--pass); border: 1px solid #bbf7d0; }
    .badge-neutral { background: var(--surface-muted); color: var(--text); border: 1px solid var(--border); }

    .split-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 16px;
      margin-bottom: 20px;
    }
    @media (max-width: 980px) {
      .split-grid { grid-template-columns: 1fr; }
    }
    .section-title {
      margin: 0 0 12px;
      font-size: 1rem;
      font-weight: 700;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .summary-item {
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px 14px;
      margin-bottom: 10px;
      cursor: pointer;
      transition: border-color 0.15s ease, background 0.15s ease;
    }
    .summary-item:hover { border-color: var(--primary); background: #fafcff; }
    .summary-item:last-child { margin-bottom: 0; }
    .summary-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }
    .progress-track {
      width: 100%;
      height: 7px;
      background: var(--surface-muted);
      border-radius: 999px;
      overflow: hidden;
      margin: 8px 0 6px;
    }
    .progress-fill {
      height: 100%;
      background: var(--primary);
      border-radius: 999px;
    }
    .rule-chips {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 6px;
    }
    .chip {
      font-size: 0.74rem;
      padding: 2px 7px;
      border-radius: 6px;
      background: var(--surface-muted);
      border: 1px solid var(--border);
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    }

    .filters {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-bottom: 14px;
      align-items: center;
    }
    .filters select,
    .filters input {
      border: 1px solid var(--border);
      border-radius: 7px;
      padding: 7px 10px;
      font-size: 0.85rem;
      background: var(--surface);
      color: var(--text);
    }
    .filters input[type="search"] { flex: 1; min-width: 220px; }

    .table-wrap { overflow-x: auto; }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.85rem;
    }
    th, td {
      text-align: left;
      padding: 11px 10px;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
    }
    th {
      font-size: 0.76rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--text-muted);
      background: var(--surface-muted);
    }
    code, .mono {
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 0.8rem;
    }
    .fix-box {
      background: #f0fdf4;
      border: 1px solid #bbf7d0;
      border-radius: 6px;
      padding: 7px 9px;
      color: #14532d;
      font-size: 0.8rem;
      margin-top: 4px;
      word-break: break-word;
    }
    .val-diff {
      margin-top: 5px;
      font-size: 0.78rem;
      color: var(--text-muted);
    }
    .val-diff span {
      display: block;
      margin-top: 2px;
      word-break: break-word;
    }

    .modal-backdrop {
      position: fixed;
      inset: 0;
      background: rgba(15, 23, 42, 0.55);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 20px;
      z-index: 50;
    }
    .modal-backdrop.open { display: flex; }
    .modal {
      background: var(--surface);
      border-radius: 12px;
      width: min(980px, 100%);
      max-height: 88vh;
      display: flex;
      flex-direction: column;
      overflow: hidden;
      box-shadow: 0 20px 45px rgba(15, 23, 42, 0.25);
    }
    .modal-header {
      padding: 14px 18px;
      border-bottom: 1px solid var(--border);
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .modal-body {
      padding: 16px;
      overflow: auto;
      background: #f8fafc;
    }
    iframe.preview-frame {
      width: 100%;
      height: 440px;
      background: #ffffff;
      border: 1px solid var(--border);
      border-radius: 8px;
    }
  </style>
</head>
<body>
  <div class="container">
    <header class="topbar">
      <div class="brand">
        <h1>AI Localization (i18n) &amp; RTL Layout QA Validator</h1>
        <p id="meta-subtitle">Loading validation report...</p>
      </div>
      <div class="controls">
        <label class="control-group">
          <span>Expansion Limit (%)</span>
          <input id="ctrl-threshold" type="number" min="10" max="200" step="5" value="40" style="width: 68px;">
        </label>
        <label class="control-group">
          <span>AI Mode</span>
          <select id="ctrl-aimode">
            <option value="auto" selected>auto</option>
            <option value="fallback">fallback</option>
            <option value="gemini">gemini</option>
            <option value="openai">openai</option>
            <option value="off">off</option>
          </select>
        </label>
        <button id="btn-run" class="btn-primary" type="button">Run Validator</button>
      </div>
    </header>

    <section class="kpi-grid">
      <div class="card">
        <div class="kpi-label">QA Status &amp; Score</div>
        <div class="kpi-value">
          <span id="kpi-score">--</span>
          <span id="kpi-status-badge" class="badge badge-neutral">--</span>
        </div>
        <div class="kpi-sub" id="kpi-baseline">Baseline: --</div>
      </div>
      <div class="card">
        <div class="kpi-label">Total Defects</div>
        <div class="kpi-value" id="kpi-total">--</div>
        <div class="kpi-sub" id="kpi-sources">Deterministic: -- | AI: --</div>
      </div>
      <div class="card">
        <div class="kpi-label">Severity Breakdown</div>
        <div class="rule-chips" id="kpi-severities" style="margin-top: 10px;"></div>
      </div>
      <div class="card">
        <div class="kpi-label">AI Repair Engine (R10)</div>
        <div class="kpi-value" style="font-size: 1.25rem;" id="kpi-aimode">--</div>
        <div class="kpi-sub" id="kpi-ainotes">--</div>
      </div>
    </section>

    <section class="split-grid">
      <div class="card">
        <div class="section-title">
          <span>Locale Parity &amp; Integrity (R01–R05, R10)</span>
          <span class="kpi-sub">Click card to filter</span>
        </div>
        <div id="locale-list"></div>
      </div>
      <div class="card">
        <div class="section-title">
          <span>HTML/CSS RTL &amp; Overflow Audit (R06–R10)</span>
          <span class="kpi-sub">Click card to filter</span>
        </div>
        <div id="template-list"></div>
      </div>
    </section>

    <section class="card">
      <div class="section-title">
        <span>Defect &amp; Automated Repair Explorer (<span id="filtered-count">0</span>)</span>
        <button id="btn-reset-filters" class="btn-secondary" type="button">Reset Filters</button>
      </div>
      <div class="filters">
        <select id="filter-rule"><option value="">All Rules (R01–R10)</option></select>
        <select id="filter-severity">
          <option value="">All Severities</option>
          <option value="critical">critical</option>
          <option value="high">high</option>
          <option value="medium">medium</option>
          <option value="low">low</option>
        </select>
        <select id="filter-file"><option value="">All Files</option></select>
        <input id="filter-search" type="search" placeholder="Search key path, selector, message, or suggested fix...">
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th style="width: 90px;">ID / Rule</th>
              <th style="width: 95px;">Severity</th>
              <th style="width: 210px;">Location</th>
              <th>Issue &amp; Values</th>
              <th style="width: 340px;">Suggested Fix (AI / Heuristic)</th>
            </tr>
          </thead>
          <tbody id="defects-tbody"></tbody>
        </table>
      </div>
    </section>
  </div>

  <div id="preview-modal" class="modal-backdrop" role="dialog" aria-modal="true">
    <div class="modal">
      <div class="modal-header">
        <strong id="preview-title">Template Preview</strong>
        <button id="btn-close-modal" class="btn-secondary" type="button">Close</button>
      </div>
      <div class="modal-body">
        <iframe id="preview-iframe" class="preview-frame" sandbox="allow-same-origin"></iframe>
      </div>
    </div>
  </div>

  <script>
    let currentReport = null;

    function esc(str) {
      if (str === null || str === undefined) return "";
      return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function renderReport(report) {
      currentReport = report;
      const sum = report.summary;

      document.getElementById("meta-subtitle").textContent =
        `Generated ${report.generated_at} • Schema v${report.schema_version} • Expansion Threshold +${Math.round(report.expansion_threshold * 100)}%`;

      document.getElementById("kpi-score").textContent = `${sum.qa_score}/100`;
      const statusBadge = document.getElementById("kpi-status-badge");
      statusBadge.textContent = sum.overall_status;
      statusBadge.className = "badge " + (
        sum.overall_status === "PASS" ? "badge-pass" :
        sum.overall_status === "WARN" ? "badge-warn" : "badge-fail"
      );
      document.getElementById("kpi-baseline").textContent = `Baseline: ${report.baseline_file} (${report.baseline_locale})`;

      document.getElementById("kpi-total").textContent = sum.total_defects;
      document.getElementById("kpi-sources").textContent =
        `Deterministic: ${sum.deterministic_defects} | AI-Assisted: ${sum.ai_assisted_defects}`;

      const sevOrder = ["critical", "high", "medium", "low", "info"];
      document.getElementById("kpi-severities").innerHTML = sevOrder
        .filter(s => sum.by_severity[s])
        .map(s => `<span class="badge sev-${s}">${s}: ${sum.by_severity[s]}</span>`)
        .join("");

      document.getElementById("kpi-aimode").textContent = report.ai_repair.mode;
      document.getElementById("kpi-ainotes").textContent =
        `${report.ai_repair.repairs_generated} repairs • ${report.ai_repair.additional_ai_defects} R10 findings`;

      // Locale cards
      document.getElementById("locale-list").innerHTML = report.locale_summaries.map(ls => `
        <div class="summary-item" onclick="filterByFile('${esc(ls.file)}')">
          <div class="summary-top">
            <div>
              <strong>${esc(ls.locale.toUpperCase())}</strong>
              <span class="mono" style="color:var(--text-muted); margin-left:6px;">${esc(ls.file)}</span>
            </div>
            <div>
              <span class="badge badge-neutral">${esc(ls.format)} • ${esc(ls.direction)}</span>
              <span class="badge ${ls.defect_count ? 'sev-high' : 'badge-pass'}">${ls.defect_count} defects</span>
            </div>
          </div>
          <div class="progress-track"><div class="progress-fill" style="width:${ls.key_parity_pct}%"></div></div>
          <div class="kpi-sub">Key Parity: <strong>${ls.key_parity_pct}%</strong> (${ls.present_keys}/${ls.total_baseline_keys})</div>
          <div class="rule-chips">
            ${Object.entries(ls.defects_by_rule).map(([r, c]) => `<span class="chip">${esc(r)}: ${c}</span>`).join("")}
          </div>
        </div>
      `).join("");

      // Template cards
      document.getElementById("template-list").innerHTML = report.template_summaries.map(ts => {
        const fname = ts.file.split("/").pop();
        return `
          <div class="summary-item" onclick="filterByFile('${esc(ts.file)}')">
            <div class="summary-top">
              <div>
                <strong>${esc(fname)}</strong>
                <span class="badge badge-neutral" style="margin-left:6px;">lang=${esc(ts.declared_lang || "MISSING")}</span>
                <span class="badge badge-neutral">dir=${esc(ts.declared_dir || "MISSING")}</span>
              </div>
              <div style="display:flex; gap:6px; align-items:center;">
                <button class="btn-secondary" type="button" onclick="event.stopPropagation(); openPreview('${esc(fname)}', '${esc(ts.file)}')">Preview HTML</button>
                <span class="badge ${ts.defect_count ? 'sev-high' : 'badge-pass'}">${ts.defect_count} defects</span>
              </div>
            </div>
            <div class="kpi-sub" style="margin-top:6px;">Referenced i18n keys: ${ts.i18n_keys_referenced.length}</div>
            <div class="rule-chips">
              ${Object.entries(ts.defects_by_rule).map(([r, c]) => `<span class="chip">${esc(r)}: ${c}</span>`).join("")}
            </div>
          </div>
        `;
      }).join("");

      // Populate filter dropdowns
      const ruleSel = document.getElementById("filter-rule");
      const prevRule = ruleSel.value;
      ruleSel.innerHTML = `<option value="">All Rules (R01–R10)</option>` +
        Object.keys(sum.by_rule).sort().map(r => `<option value="${esc(r)}">${esc(r)} (${sum.by_rule[r]})</option>`).join("");
      ruleSel.value = prevRule;

      const fileSel = document.getElementById("filter-file");
      const prevFile = fileSel.value;
      const files = [...new Set(report.defects.map(d => d.location.file))].sort();
      fileSel.innerHTML = `<option value="">All Files</option>` +
        files.map(f => `<option value="${esc(f)}">${esc(f)}</option>`).join("");
      fileSel.value = prevFile;

      renderDefectRows();
    }

    function filterByFile(file) {
      document.getElementById("filter-file").value = file;
      renderDefectRows();
    }

    function renderDefectRows() {
      if (!currentReport) return;
      const ruleF = document.getElementById("filter-rule").value;
      const sevF = document.getElementById("filter-severity").value;
      const fileF = document.getElementById("filter-file").value;
      const query = document.getElementById("filter-search").value.trim().toLowerCase();

      const filtered = currentReport.defects.filter(d => {
        if (ruleF && d.rule_id !== ruleF) return false;
        if (sevF && d.severity !== sevF) return false;
        if (fileF && d.location.file !== fileF) return false;
        if (query) {
          const hay = [
            d.id, d.rule_id, d.rule_name, d.message,
            d.location.file, d.location.key_path, d.location.selector,
            d.baseline_value, d.actual_value, d.suggested_fix
          ].filter(Boolean).join(" ").toLowerCase();
          if (!hay.includes(query)) return false;
        }
        return true;
      });

      document.getElementById("filtered-count").textContent = filtered.length;
      document.getElementById("defects-tbody").innerHTML = filtered.map(d => {
        const locParts = [esc(d.location.file)];
        if (d.location.line) locParts.push(`line ${d.location.line}`);
        if (d.location.key_path) locParts.push(`key: <code>${esc(d.location.key_path)}</code>`);
        if (d.location.selector) locParts.push(`sel: <code>${esc(d.location.selector)}</code>`);
        return `
          <tr>
            <td>
              <div class="mono"><strong>${esc(d.id)}</strong></div>
              <span class="chip">${esc(d.rule_id)}</span>
            </td>
            <td>
              <span class="badge sev-${esc(d.severity)}">${esc(d.severity)}</span>
              <div class="kpi-sub" style="margin-top:4px;">${esc(d.source)}</div>
            </td>
            <td>${locParts.join("<br>")}</td>
            <td>
              <div>${esc(d.message)}</div>
              <div class="val-diff">
                ${d.baseline_value !== null ? `<span><strong>Baseline:</strong> <code>${esc(d.baseline_value)}</code></span>` : ""}
                ${d.actual_value !== null ? `<span><strong>Actual:</strong> <code>${esc(d.actual_value)}</code></span>` : ""}
              </div>
            </td>
            <td>
              ${d.suggested_fix ? `<div class="fix-box">${esc(d.suggested_fix)}</div>` : `<span class="kpi-sub">—</span>`}
              ${d.repair_confidence !== null ? `<div class="kpi-sub" style="margin-top:4px;">Mode: ${esc(d.repair_mode)} • Confidence: ${Math.round(d.repair_confidence * 100)}%</div>` : ""}
            </td>
          </tr>
        `;
      }).join("");
    }

    async function loadInitialReport() {
      const res = await fetch("/api/report");
      const data = await res.json();
      renderReport(data);
    }

    async function runValidationNow() {
      const btn = document.getElementById("btn-run");
      btn.disabled = true;
      btn.textContent = "Running...";
      try {
        const thresholdPct = parseFloat(document.getElementById("ctrl-threshold").value) || 40;
        const aiMode = document.getElementById("ctrl-aimode").value || "auto";
        const res = await fetch("/api/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            expansion_threshold: Math.max(0.05, thresholdPct / 100.0),
            ai_mode: aiMode
          })
        });
        const data = await res.json();
        renderReport(data);
      } finally {
        btn.disabled = false;
        btn.textContent = "Run Validator";
      }
    }

    function openPreview(name, relPath) {
      document.getElementById("preview-title").textContent = `Live Template Preview — ${relPath}`;
      document.getElementById("preview-iframe").src = `/api/template?name=${encodeURIComponent(name)}`;
      document.getElementById("preview-modal").classList.add("open");
    }

    document.getElementById("btn-close-modal").addEventListener("click", () => {
      document.getElementById("preview-modal").classList.remove("open");
      document.getElementById("preview-iframe").src = "about:blank";
    });
    document.getElementById("btn-run").addEventListener("click", runValidationNow);
    document.getElementById("btn-reset-filters").addEventListener("click", () => {
      document.getElementById("filter-rule").value = "";
      document.getElementById("filter-severity").value = "";
      document.getElementById("filter-file").value = "";
      document.getElementById("filter-search").value = "";
      renderDefectRows();
    });
    ["filter-rule", "filter-severity", "filter-file"].forEach(id => {
      document.getElementById(id).addEventListener("change", renderDefectRows);
    });
    document.getElementById("filter-search").addEventListener("input", renderDefectRows);

    loadInitialReport();
  </script>
</body>
</html>
"""
