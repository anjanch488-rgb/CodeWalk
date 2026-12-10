/* Mermaid.js Flowchart Renderer & Execution Step Synchronizer */

window.CodeWalkFlowchart = (() => {
  let initialized = false;
  let currentFlow = null;
  let renderSeq = 0;

  function ensureInit() {
    if (initialized || !window.mermaid) return;
    window.mermaid.initialize({
      startOnLoad: false,
      securityLevel: "strict",
      theme: "base",
      themeVariables: {
        background: "#050910",
        primaryColor: "#0c1c2e",
        primaryTextColor: "#eef6ff",
        primaryBorderColor: "#00e5ff",
        lineColor: "#38bdf8",
        secondaryColor: "#10253d",
        tertiaryColor: "#09131f",
        fontFamily: "Inter, sans-serif",
        fontSize: "14px",
      },
      flowchart: {
        curve: "basis",
        padding: 16,
      },
    });
    initialized = true;
  }

  async function render(flowchartOutput) {
    currentFlow = flowchartOutput || null;
    const area = document.getElementById("flowchartRenderArea");
    const sourceCodeEl = document.getElementById("mermaidSourceCode");
    const summaryBadge = document.getElementById("flowchartSummaryBadge");
    const exportBtn = document.getElementById("downloadSvgBtn");

    if (!area) return;
    if (!currentFlow || !currentFlow.mermaid_code) {
      area.innerHTML = '<p class="muted-text">No flowchart generated yet.</p>';
      if (sourceCodeEl) sourceCodeEl.textContent = "";
      if (exportBtn) exportBtn.disabled = true;
      return;
    }

    if (sourceCodeEl) sourceCodeEl.textContent = currentFlow.mermaid_code;
    if (summaryBadge) {
      summaryBadge.textContent = currentFlow.validated ? "Validated Mermaid" : "Mermaid.js";
    }

    if (!window.mermaid) {
      area.innerHTML = `<pre class="code-preview">${escapeHtml(currentFlow.mermaid_code)}</pre>`;
      if (exportBtn) exportBtn.disabled = true;
      return;
    }

    ensureInit();
    renderSeq += 1;
    const svgId = `cwFlowSvg_${renderSeq}`;
    try {
      const { svg } = await window.mermaid.render(svgId, currentFlow.mermaid_code);
      area.innerHTML = svg;
      if (exportBtn) exportBtn.disabled = false;
    } catch (err) {
      area.innerHTML = `<div class="callout-note"><h4>Diagram Render Fallback</h4><p>${escapeHtml(String(err))}</p><pre class="code-preview">${escapeHtml(currentFlow.mermaid_code)}</pre></div>`;
      if (exportBtn) exportBtn.disabled = true;
    }
  }

  function highlightLine(lineNumber) {
    const area = document.getElementById("flowchartRenderArea");
    const syncBadge = document.getElementById("flowSyncBadge");
    if (!area) return;

    area.querySelectorAll(".cw-active-flow-node").forEach((el) => {
      el.classList.remove("cw-active-flow-node");
    });

    if (!currentFlow || !lineNumber) {
      if (syncBadge) syncBadge.textContent = "No active step";
      return;
    }

    const map = currentFlow.node_line_map || {};
    const matchedIds = Object.entries(map)
      .filter(([, lines]) => Array.isArray(lines) && lines.includes(lineNumber))
      .map(([nodeId]) => nodeId);

    matchedIds.forEach((nodeId) => {
      const selectors = [
        `g[data-id="${nodeId}"]`,
        `g[id^="flowchart-${nodeId}-"]`,
        `g[id="${nodeId}"]`,
      ];
      selectors.forEach((sel) => {
        area.querySelectorAll(sel).forEach((nodeEl) => {
          nodeEl.classList.add("cw-active-flow-node");
        });
      });
    });

    if (syncBadge) {
      syncBadge.textContent = matchedIds.length
        ? `Synced Line ${lineNumber} (${matchedIds.join(", ")})`
        : `Line ${lineNumber}`;
    }
  }

  function downloadSvg() {
    const area = document.getElementById("flowchartRenderArea");
    const svgEl = area ? area.querySelector("svg") : null;
    if (!svgEl) return;
    const serializer = new XMLSerializer();
    const blob = new Blob([serializer.serializeToString(svgEl)], { type: "image/svg+xml" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "codewalk-flowchart.svg";
    a.click();
    URL.revokeObjectURL(url);
  }

  function getMermaidCode() {
    return currentFlow ? currentFlow.mermaid_code : "";
  }

  function escapeHtml(text) {
    return text.replace(/[&<>"']/g, (ch) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[ch]));
  }

  return { render, highlightLine, downloadSvg, getMermaidCode };
})();
