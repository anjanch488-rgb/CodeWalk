/* CodeWalk AI Main Application Controller */

(() => {
  const SAMPLES = [
    {
      id: "py-fibonacci",
      title: "Recursive Fibonacci (Python)",
      language: "python",
      filename: "fibonacci.py",
      desc: "Watch recursion, call stack frames, and return values step by step.",
      code: `def fib(n):
    if n <= 1:
        return n
    return fib(n - 1) + fib(n - 2)

results = []
for i in range(5):
    val = fib(i)
    results.append(val)

print("Fibonacci:", results)`,
    },
    {
      id: "py-bubble",
      title: "Bubble Sort Loops (Python)",
      language: "python",
      filename: "bubble_sort.py",
      desc: "Inspect nested loop iteration counts and in-place array swaps.",
      code: `def bubble_sort(nums):
    n = len(nums)
    for i in range(n):
        for j in range(0, n - i - 1):
            if nums[j] > nums[j + 1]:
                nums[j], nums[j + 1] = nums[j + 1], nums[j]
    return nums

data = [5, 2, 8, 1, 3]
sorted_data = bubble_sort(data)
print("Sorted:", sorted_data)`,
    },
    {
      id: "py-buggy",
      title: "Buggy Average Finder (Debug Demo)",
      language: "python",
      filename: "buggy_avg.py",
      desc: "Test the AI Debugger on an off-by-one loop and zero-division edge case.",
      code: `def calculate_average(numbers):
    total = 0
    for i in range(1, len(numbers)):
        total += numbers[i]
    return total / len(numbers)

print(calculate_average([10, 20, 30]))
print(calculate_average([]))`,
    },
    {
      id: "js-factorial",
      title: "Factorial Loop (JavaScript)",
      language: "javascript",
      filename: "factorial.js",
      desc: "Static analysis, flowchart, and AI explanation for JavaScript.",
      code: `function factorial(n) {
  let result = 1;
  for (let i = 2; i <= n; i++) {
    result *= i;
  }
  return result;
}

const answer = factorial(5);
console.log("5! =", answer);`,
    },
    {
      id: "cpp-binary-search",
      title: "Binary Search (C++)",
      language: "cpp",
      filename: "binary_search.cpp",
      desc: "Inspect C++ structure, branching flowchart, and complexity.",
      code: `#include <iostream>
#include <vector>

int binarySearch(const std::vector<int>& arr, int target) {
    int left = 0, right = (int)arr.size() - 1;
    while (left <= right) {
        int mid = left + (right - left) / 2;
        if (arr[mid] == target) return mid;
        if (arr[mid] < target) left = mid + 1;
        else right = mid - 1;
    }
    return -1;
}`,
    },
  ];

  const VIEW_META = {
    dashboard: ["Dashboard", "Learn how code works by watching it, not just reading it"],
    analyzer: ["Code Analyzer", "Paste code and get a simple line-by-line explanation"],
    visualizer: ["Watch It Run", "See your code run one step at a time, explained in simple words"],
    flowcharts: ["Flowcharts", "A map of how your code flows, with questions and loops"],
    debugger: ["AI Debugger", "Find mistakes and learn how to fix them (your original code stays safe)"],
    history: ["Code History", "SQLite-persisted workspace sessions"],
    settings: ["Settings", "AI provider preferences, connection check & sandbox status"],
  };

  const AGENTS_CATALOG = [
    ["Orchestrator Agent", "Routes tasks & verifies static pre-checks"],
    ["Code Analysis Agent", "Extracts functions, variables & Big-O complexity"],
    ["Execution Analysis Agent", "Runs isolated Python trace sandbox"],
    ["Explanation Agent", "Writes beginner-friendly line-by-line notes"],
    ["Flowchart Agent", "Builds Mermaid graph with line mappings"],
    ["Debugging Agent", "Finds syntax/logic bugs & suggests fixes"],
    ["Review Agent", "Validates Pydantic schemas & Mermaid syntax"],
  ];

  const state = {
    language: "python",
    filename: "fibonacci.py",
    latestResponse: null,
    latestDebug: null,
    preferences: {
      ai_provider: "gemini",
      model: "gemini-2.5-flash",
      auto_save_history: true,
      execution_speed_ms: 800,
      show_line_numbers: true,
      reduced_motion: false,
    },
    availableModels: {},
    listeningDebounce: null,
    busy: false,
  };

  function showAlert(message, isError = false) {
    const box = document.getElementById("globalAlert");
    const text = document.getElementById("globalAlertText");
    if (!box || !text) return;
    text.textContent = message;
    box.classList.toggle("error", isError);
    box.classList.remove("hidden");
  }

  function hideAlert() {
    const box = document.getElementById("globalAlert");
    if (box) box.classList.add("hidden");
  }

  function switchView(viewName) {
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === viewName);
    });
    document.querySelectorAll(".app-view").forEach((section) => {
      section.classList.toggle("active", section.id === `view-${viewName}`);
    });

    const meta = VIEW_META[viewName] || ["CodeWalk AI", ""];
    document.getElementById("viewTitle").textContent = meta[0];
    document.getElementById("viewSubtitle").textContent = meta[1];

    // Close mobile sidebar if open
    document.getElementById("sidebar")?.classList.remove("open");
    document.getElementById("sidebarBackdrop")?.classList.add("hidden");

    if (viewName === "history") {
      window.CodeWalkHistory.refresh();
    }
    if (viewName === "settings") {
      loadSettingsPanel();
    }
  }

  function setLoading(isLoading, robotText = "Analyzing code with LangGraph agents...") {
    state.busy = isLoading;
    const analyzeBtn = document.getElementById("analyzeBtn");
    const spinner = analyzeBtn?.querySelector(".btn-spinner");
    if (spinner) spinner.classList.toggle("hidden", !isLoading);

    ["analyzeBtn", "explainBtn", "runTraceBtn", "vizRunBtn", "generateFlowchartBtn", "runDebugBtn"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.disabled = isLoading;
    });

    if (isLoading) {
      window.CodeWalkRobot.setState("analyzing", robotText);
    }
  }

  function getEditorPayload(extra = {}) {
    return {
      code: window.CodeWalkEditor.getCode(),
      language: state.language,
      filename: state.filename,
      user_question: document.getElementById("userQuestionInput")?.value?.trim() || null,
      ...extra,
    };
  }

  async function runAction(actionName, apiCall, robotLoadingMsg, onSuccess) {
    const code = window.CodeWalkEditor.getCode();
    if (!code.trim()) {
      window.CodeWalkRobot.setState("error", "Editor is empty. Paste or upload some code first.");
      showAlert("Please enter or upload source code first.", true);
      return;
    }

    hideAlert();
    window.CodeWalkRobot.setState("thinking", `Sending request to ${actionName}...`);
    setLoading(true, robotLoadingMsg);

    try {
      const res = await apiCall();
      state.latestResponse = res;
      if (res.ai_notice) {
        showAlert(res.ai_notice, false);
      }
      updateAiBadge(res.ai_mode);
      renderAgentPipeline(res.agent_trace || []);
      onSuccess(res);

      window.CodeWalkRobot.setState(res.robot_state || "success", res.robot_message || "Done.");

      if (state.preferences.auto_save_history && actionName === "analyze") {
        await saveCurrentToHistory(true);
      }
    } catch (err) {
      window.CodeWalkRobot.setState("error", err.message);
      showAlert(err.message, true);
    } finally {
      setLoading(false);
    }
  }

  function updateAiBadge(aiMode) {
    const badge = document.getElementById("aiModeBadge");
    if (!badge) return;
    if (aiMode === "live_ai") {
      badge.className = "badge badge-emerald";
      badge.textContent = "Live AI";
    } else {
      badge.className = "badge badge-amber";
      badge.textContent = "Deterministic";
    }
  }

  function applyPipelineOutputs(res) {
    if (res.analysis) {
      renderAnalysis(res.analysis);
    }
    if (res.explanation) {
      renderExplanation(res.explanation);
    }
    if (res.execution) {
      window.CodeWalkVisualizer.loadTrace(window.CodeWalkEditor.getCode(), res.execution);
      const dashSteps = document.getElementById("dashStepsMetric");
      if (dashSteps) dashSteps.textContent = String((res.execution.steps || []).length);
    }
    if (res.flowchart) {
      window.CodeWalkFlowchart.render(res.flowchart);
    }
    if (res.debug) {
      renderDebugResult(res.debug);
    }
    renderReviewAndTrace(res.agent_trace || [], res.review);
  }

  function renderAnalysis(analysis) {
    const dashLang = document.getElementById("dashLangMetric");
    const dashSymbols = document.getElementById("dashSymbolsMetric");
    if (dashLang) dashLang.textContent = state.language.toUpperCase();
    if (dashSymbols) {
      dashSymbols.textContent = `${analysis.functions.length} / ${analysis.variables.length}`;
    }

    const complexityBox = document.getElementById("complexityBox");
    if (complexityBox) {
      complexityBox.innerHTML = `
        <div class="complexity-stat">
          <span class="muted-text">Time Complexity</span>
          <div style="font-weight:700;color:var(--cyan);margin-top:4px;">${escapeHtml(analysis.complexity.time)}</div>
        </div>
        <div class="complexity-stat">
          <span class="muted-text">Space Complexity</span>
          <div style="font-weight:700;color:var(--blue);margin-top:4px;">${escapeHtml(analysis.complexity.space)}</div>
        </div>
      `;
    }

    const fnList = document.getElementById("functionsList");
    if (fnList) {
      fnList.innerHTML = analysis.functions.length
        ? analysis.functions.map((fn) => `
            <div class="symbol-item">
              <strong>${escapeHtml(fn.name)}(${escapeHtml(fn.params.join(", "))})</strong>
              <span class="badge badge-cyan" style="margin-left:6px;">Line ${fn.line}</span>
              ${fn.is_recursive ? '<span class="badge badge-amber" style="margin-left:4px;">Recursive</span>' : ""}
              ${fn.summary ? `<div class="muted-text" style="margin-top:4px;">${escapeHtml(fn.summary)}</div>` : ""}
            </div>
          `).join("")
        : '<span class="muted-text">No functions detected.</span>';
    }

    const varList = document.getElementById("variablesList");
    if (varList) {
      varList.innerHTML = analysis.variables.length
        ? analysis.variables.map((v) => `
            <div class="symbol-item">
              <strong>${escapeHtml(v.name)}</strong>
              <span class="badge badge-blue" style="margin-left:6px;">${escapeHtml(v.scope)} · L${v.line}</span>
              <span class="muted-text" style="margin-left:6px;">(${escapeHtml(v.inferred_type)})</span>
              ${v.role ? `<div class="muted-text" style="margin-top:4px;">${escapeHtml(v.role)}</div>` : ""}
            </div>
          `).join("")
        : '<span class="muted-text">No variables detected.</span>';
    }

    const ctrlList = document.getElementById("controlsList");
    if (ctrlList) {
      ctrlList.innerHTML = analysis.control_structures.length
        ? analysis.control_structures.map((c) => `
            <div class="symbol-item">
              <span class="badge badge-cyan">${escapeHtml(c.kind)}</span>
              <strong style="margin-left:6px;">Line ${c.line}</strong>
              <div class="muted-text" style="margin-top:4px;">${escapeHtml(c.label)}</div>
            </div>
          `).join("")
        : '<span class="muted-text">Sequential execution (no loops/branches).</span>';
    }
  }

  function renderExplanation(exp) {
    const overviewEl = document.getElementById("explanationOverview");
    const listEl = document.getElementById("lineExplanationsList");
    const conceptsEl = document.getElementById("conceptsList");

    if (overviewEl) {
      overviewEl.textContent = exp.overview || "Line-by-line walkthrough ready.";
      overviewEl.classList.remove("muted-text");
    }

    if (listEl) {
      listEl.innerHTML = "";
      (exp.line_explanations || []).forEach((item) => {
        const card = document.createElement("div");
        card.className = "line-exp-card";
        card.innerHTML = `
          <div class="line-exp-head">
            <span class="badge badge-cyan">Line ${item.line}</span>
            ${item.concept ? `<span class="badge badge-blue">${escapeHtml(item.concept)}</span>` : ""}
          </div>
          ${item.code ? `<div class="line-code-snippet">${escapeHtml(item.code.trim())}</div>` : ""}
          <p class="line-exp-text">${escapeHtml(item.explanation)}</p>
        `;
        card.addEventListener("click", () => {
          document.querySelectorAll(".line-exp-card").forEach((c) => c.classList.remove("active"));
          card.classList.add("active");
          window.CodeWalkEditor.highlightLine(item.line);
          window.CodeWalkRobot.setState("speaking", `Line ${item.line}: ${item.explanation.slice(0, 85)}`);
        });
        listEl.appendChild(card);
      });
    }

    if (conceptsEl) {
      conceptsEl.innerHTML = (exp.key_concepts || []).length
        ? exp.key_concepts.map((c) => `
            <div class="symbol-item" style="padding:12px;">
              <strong>${escapeHtml(c.title)}</strong>
              <p style="margin:6px 0;">${escapeHtml(c.explanation)}</p>
              ${c.example ? `<pre class="code-preview" style="min-height:auto;">${escapeHtml(c.example)}</pre>` : ""}
            </div>
          `).join("")
        : '<span class="muted-text">Run analysis to view key concepts.</span>';
    }
  }

  function renderReviewAndTrace(agentTrace, review) {
    const traceEl = document.getElementById("agentTraceList");
    const reviewEl = document.getElementById("reviewChecksBox");

    if (traceEl) {
      traceEl.innerHTML = agentTrace.map((t) => `
        <div class="symbol-item" style="margin-bottom:8px;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong>${escapeHtml(t.agent)}</strong>
            <span class="badge ${t.status === "completed" ? "badge-emerald" : t.status === "fallback" ? "badge-amber" : "badge-muted"}">${escapeHtml(t.status)}</span>
          </div>
          <div class="muted-text" style="margin-top:4px;">${escapeHtml(t.summary)}</div>
        </div>
      `).join("");
    }

    if (reviewEl && review) {
      reviewEl.innerHTML = `
        <div class="callout-note">
          <h4>Review Agent Verification</h4>
          <p>${(review.checks_passed || []).map((c) => `✓ ${escapeHtml(c)}`).join("<br/>")}</p>
          ${(review.warnings || []).length ? `<p style="color:var(--amber);">${review.warnings.map((w) => `⚠ ${escapeHtml(w)}`).join("<br/>")}</p>` : ""}
        </div>
      `;
    }
  }

  function renderDebugResult(debug) {
    state.latestDebug = debug;
    const countBadge = document.getElementById("debugIssueCountBadge");
    const summaryBox = document.getElementById("debugSummaryBox");
    const issuesEl = document.getElementById("debugIssuesList");
    const origEl = document.getElementById("debugOriginalCode");
    const corrEl = document.getElementById("debugCorrectedCode");
    const changesEl = document.getElementById("debugChangesOverview");
    const applyBtn = document.getElementById("applyFixBtn");
    const copyBtn = document.getElementById("copyCorrectedBtn");

    if (countBadge) {
      countBadge.className = `badge ${debug.has_issues ? "badge-amber" : "badge-emerald"}`;
      countBadge.textContent = debug.has_issues ? `${debug.issues.length} issue(s)` : "Clean";
    }
    if (summaryBox) summaryBox.textContent = debug.summary || "";
    if (origEl) origEl.textContent = debug.original_code || "";
    if (corrEl) corrEl.textContent = debug.corrected_code || "";

    const canApply = Boolean(debug.corrected_code && debug.corrected_code !== debug.original_code);
    if (applyBtn) applyBtn.disabled = !canApply;
    if (copyBtn) copyBtn.disabled = !debug.corrected_code;

    if (issuesEl) {
      issuesEl.innerHTML = (debug.issues || []).length
        ? debug.issues.map((iss) => `
            <div class="debug-issue-card">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                <strong>${escapeHtml(iss.title)}</strong>
                <span class="badge ${iss.severity === "error" ? "badge-red" : "badge-amber"}">
                  ${escapeHtml(iss.severity)}${iss.line ? ` · L${iss.line}` : ""}
                </span>
              </div>
              <p style="margin:4px 0;"><strong>Cause:</strong> ${escapeHtml(iss.cause)}</p>
              <p style="margin:4px 0;color:var(--cyan);"><strong>Fix:</strong> ${escapeHtml(iss.suggestion)}</p>
            </div>
          `).join("")
        : '<p class="muted-text">No bugs detected.</p>';
    }

    if (changesEl) {
      changesEl.innerHTML = (debug.changes_overview || []).map((c) => `
        <div class="symbol-item">• ${escapeHtml(c)}</div>
      `).join("");
    }
  }

  function renderAgentPipeline(activeTrace = []) {
    const container = document.getElementById("dashboardAgentList");
    if (!container) return;
    const map = new Map(activeTrace.map((t) => [t.agent, t]));
    container.innerHTML = AGENTS_CATALOG.map(([name, role]) => {
      const hit = map.get(name);
      const badgeCls = !hit
        ? "badge-muted"
        : hit.status === "completed"
          ? "badge-emerald"
          : hit.status === "fallback"
            ? "badge-amber"
            : "badge-blue";
      return `
        <div class="agent-row">
          <div>
            <strong>${escapeHtml(name)}</strong>
            <div><span>${escapeHtml(hit ? hit.summary : role)}</span></div>
          </div>
          <span class="badge ${badgeCls}">${escapeHtml(hit ? hit.status : "ready")}</span>
        </div>
      `;
    }).join("");
  }

  async function saveCurrentToHistory(silent = false) {
    const code = window.CodeWalkEditor.getCode();
    if (!code.trim()) return;
    const summary =
      (state.latestResponse?.analysis?.summary) ||
      (state.latestResponse?.explanation?.overview) ||
      `${state.language.toUpperCase()} analysis session`;
    try {
      await window.CodeWalkAPI.createHistory({
        language: state.language,
        code,
        title: `${state.filename || state.language.toUpperCase()}`,
        summary: summary.slice(0, 500),
        analysis_payload: state.latestResponse,
      });
      if (!silent) {
        window.CodeWalkRobot.setState("success", "Saved code & analysis to SQLite history.");
      }
      await window.CodeWalkHistory.refresh();
    } catch (err) {
      if (!silent) showAlert(err.message, true);
    }
  }

  function loadSample(sample) {
    if (!sample) return;
    state.language = sample.language;
    state.filename = sample.filename;
    document.getElementById("languageSelect").value = sample.language;
    document.getElementById("editorFileLabel").textContent = sample.filename;
    window.CodeWalkEditor.setLanguage(sample.language);
    window.CodeWalkEditor.setCode(sample.code);
    window.CodeWalkRobot.setState("listening", `Loaded "${sample.title}". Ready to analyze!`);
  }

  async function checkBackendHealth() {
    const statusBadge = document.getElementById("backendStatusBadge");
    try {
      const health = await window.CodeWalkAPI.health();
      if (statusBadge) {
        statusBadge.className = "badge badge-emerald";
        statusBadge.textContent = "Online";
      }
      updateAiBadge(health.api_key_configured ? "live_ai" : "deterministic_fallback");
    } catch (_) {
      if (statusBadge) {
        statusBadge.className = "badge badge-red";
        statusBadge.textContent = "Offline";
      }
    }
  }

  async function loadSettingsPanel() {
    document.getElementById("settingBackendUrl").value = window.CodeWalkAPI.getBaseUrl();
    try {
      const data = await window.CodeWalkAPI.getSettings();
      state.preferences = { ...state.preferences, ...(data.preferences || {}) };
      state.availableModels = data.available_models || {};

      document.getElementById("settingProviderSelect").value = state.preferences.ai_provider;
      populateModelSelect(state.preferences.ai_provider, state.preferences.model);
      document.getElementById("settingAutoSave").checked = Boolean(state.preferences.auto_save_history);
      document.getElementById("settingLineNumbers").checked = Boolean(state.preferences.show_line_numbers);
      document.getElementById("settingReducedMotion").checked = Boolean(state.preferences.reduced_motion);

      const ps = data.provider_status || {};
      document.getElementById("geminiKeyStatus").textContent = ps.gemini_configured ? `Saved (${ps.gemini_key_hint || "hidden"})` : "Not set. Add it below.";
      document.getElementById("openaiKeyStatus").textContent = ps.openai_compatible_configured ? "Configured in backend/.env" : "Not configured";

      const badge = document.getElementById("settingsConnBadge");
      if (badge) {
        badge.className = `badge ${ps.active_provider_configured ? "badge-emerald" : "badge-amber"}`;
        badge.textContent = ps.active_provider_configured ? "Key Configured" : "Key Missing";
      }
    } catch (err) {
      showAlert(`Could not load backend settings: ${err.message}`, true);
    }
  }

  function populateModelSelect(provider, currentModel) {
    const sel = document.getElementById("settingModelSelect");
    const customInput = document.getElementById("settingCustomModel");
    if (!sel) return;
    const list = state.availableModels[provider] || ["gemini-2.5-flash"];
    sel.innerHTML = "";
    list.forEach((m) => {
      const opt = document.createElement("option");
      opt.value = m;
      opt.textContent = m;
      sel.appendChild(opt);
    });
    if (currentModel && list.includes(currentModel)) {
      sel.value = currentModel;
      if (customInput) customInput.value = "";
    } else if (currentModel && customInput) {
      customInput.value = currentModel;
    }
  }

  function applyPreferencesToUI() {
    window.CodeWalkEditor.setLineNumbers(state.preferences.show_line_numbers);
    window.CodeWalkVisualizer.setSpeed(state.preferences.execution_speed_ms);
    const range = document.getElementById("vizSpeedRange");
    if (range) range.value = String(state.preferences.execution_speed_ms);
    document.body.classList.toggle("reduced-motion", Boolean(state.preferences.reduced_motion));
  }

  function setupFileUpload() {
    const input = document.getElementById("codeFileInput");
    const dropZone = document.getElementById("editorDropZone");
    const overlay = document.getElementById("dropOverlay");

    const extLang = {
      py: "python",
      js: "javascript",
      c: "c",
      cpp: "cpp",
      cc: "cpp",
      h: "c",
      java: "java",
    };

    function handleFile(file) {
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        const ext = (file.name.split(".").pop() || "").toLowerCase();
        const lang = extLang[ext] || state.language;
        state.language = lang;
        state.filename = file.name;
        document.getElementById("languageSelect").value = lang;
        document.getElementById("editorFileLabel").textContent = file.name;
        window.CodeWalkEditor.setLanguage(lang);
        window.CodeWalkEditor.setCode(String(reader.result || ""));
        window.CodeWalkRobot.setState("listening", `Loaded file ${file.name}. Ready for analysis.`);
      };
      reader.readAsText(file);
    }

    input?.addEventListener("change", (ev) => {
      handleFile(ev.target.files?.[0]);
      ev.target.value = "";
    });

    if (dropZone && overlay) {
      dropZone.addEventListener("dragover", (ev) => {
        ev.preventDefault();
        overlay.classList.remove("hidden");
      });
      dropZone.addEventListener("dragleave", () => overlay.classList.add("hidden"));
      dropZone.addEventListener("drop", (ev) => {
        ev.preventDefault();
        overlay.classList.add("hidden");
        handleFile(ev.dataTransfer?.files?.[0]);
      });
    }
  }

  function wireEvents() {
    // Sidebar navigation
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });
    document.querySelectorAll("[data-jump-view]").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.jumpView));
    });

    // Mobile drawer
    document.getElementById("openSidebarBtn")?.addEventListener("click", () => {
      document.getElementById("sidebar")?.classList.add("open");
      document.getElementById("sidebarBackdrop")?.classList.remove("hidden");
    });
    const closeDrawer = () => {
      document.getElementById("sidebar")?.classList.remove("open");
      document.getElementById("sidebarBackdrop")?.classList.add("hidden");
    };
    document.getElementById("closeSidebarBtn")?.addEventListener("click", closeDrawer);
    document.getElementById("sidebarBackdrop")?.addEventListener("click", closeDrawer);

    document.getElementById("dismissAlertBtn")?.addEventListener("click", hideAlert);

    // Subtabs
    document.querySelectorAll(".subtab").forEach((tab) => {
      tab.addEventListener("click", () => {
        const target = tab.dataset.subtab;
        document.querySelectorAll(".subtab").forEach((t) => t.classList.toggle("active", t === tab));
        document.querySelectorAll(".subtab-pane").forEach((p) => {
          p.classList.toggle("active", p.id === `subtab-${target}`);
        });
      });
    });

    // Language selector
    document.getElementById("languageSelect")?.addEventListener("change", (ev) => {
      state.language = ev.target.value;
      const extMap = { python: "py", javascript: "js", c: "c", cpp: "cpp", java: "java" };
      state.filename = `main.${extMap[state.language] || "txt"}`;
      document.getElementById("editorFileLabel").textContent = state.filename;
      window.CodeWalkEditor.setLanguage(state.language);
      window.CodeWalkRobot.setState("listening", `Switched language to ${state.language.toUpperCase()}.`);
    });

    // Sample selectors
    const sampleSelect = document.getElementById("sampleSelect");
    const sampleCards = document.getElementById("sampleCards");
    SAMPLES.forEach((s) => {
      if (sampleSelect) {
        const opt = document.createElement("option");
        opt.value = s.id;
        opt.textContent = s.title;
        sampleSelect.appendChild(opt);
      }
      if (sampleCards) {
        const card = document.createElement("button");
        card.type = "button";
        card.className = "sample-card";
        card.innerHTML = `
          <span class="badge badge-cyan">${escapeHtml(s.language.toUpperCase())}</span>
          <h4>${escapeHtml(s.title)}</h4>
          <p>${escapeHtml(s.desc)}</p>
        `;
        card.addEventListener("click", () => {
          loadSample(s);
          switchView("analyzer");
        });
        sampleCards.appendChild(card);
      }
    });

    sampleSelect?.addEventListener("change", (ev) => {
      const hit = SAMPLES.find((s) => s.id === ev.target.value);
      if (hit) loadSample(hit);
      ev.target.value = "";
    });

    document.getElementById("dashRunSampleBtn")?.addEventListener("click", () => {
      loadSample(SAMPLES[0]);
      switchView("analyzer");
      runAction(
        "analyze",
        () => window.CodeWalkAPI.analyze(getEditorPayload()),
        "Running full 7-agent walkthrough...",
        applyPipelineOutputs
      );
    });

    // Primary Analyzer & Workspace Actions
    document.getElementById("analyzeBtn")?.addEventListener("click", () => {
      runAction(
        "analyze",
        () => window.CodeWalkAPI.analyze(getEditorPayload()),
        "Analyzing code, execution trace & flowchart...",
        applyPipelineOutputs
      );
    });

    const triggerExplain = () =>
      runAction(
        "explain",
        () => window.CodeWalkAPI.explain(getEditorPayload()),
        "Generating beginner-friendly line explanations...",
        applyPipelineOutputs
      );

    document.getElementById("explainBtn")?.addEventListener("click", triggerExplain);
    document.getElementById("askLineBtn")?.addEventListener("click", triggerExplain);

    const triggerExecute = () =>
      runAction(
        "execute",
        () => window.CodeWalkAPI.execute({ code: window.CodeWalkEditor.getCode(), language: state.language }),
        "Tracing code inside isolated Python sandbox...",
        (res) => {
          applyPipelineOutputs(res);
          switchView("visualizer");
        }
      );

    document.getElementById("runTraceBtn")?.addEventListener("click", triggerExecute);
    document.getElementById("vizRunBtn")?.addEventListener("click", triggerExecute);

    document.getElementById("saveHistoryBtn")?.addEventListener("click", () => saveCurrentToHistory(false));

    // Visualizer controls
    document.getElementById("vizPlayBtn")?.addEventListener("click", () => window.CodeWalkVisualizer.play());
    document.getElementById("vizPauseBtn")?.addEventListener("click", () => window.CodeWalkVisualizer.pause());
    document.getElementById("vizPrevBtn")?.addEventListener("click", () => window.CodeWalkVisualizer.prevStep());
    document.getElementById("vizNextBtn")?.addEventListener("click", () => window.CodeWalkVisualizer.nextStep());
    document.getElementById("vizResetBtn")?.addEventListener("click", () => window.CodeWalkVisualizer.reset());
    document.getElementById("vizSpeedRange")?.addEventListener("input", (ev) => {
      window.CodeWalkVisualizer.setSpeed(ev.target.value);
    });

    // Sync visualizer step with Flowchart & Robot
    window.CodeWalkVisualizer.setOnStepChange((step) => {
      if (!step) {
        window.CodeWalkFlowchart.highlightLine(null);
        return;
      }
      window.CodeWalkFlowchart.highlightLine(step.line);
    });

    // Flowchart view controls
    document.getElementById("generateFlowchartBtn")?.addEventListener("click", () => {
      runAction(
        "flowchart",
        () => window.CodeWalkAPI.flowchart(getEditorPayload()),
        "Building Mermaid control-flow diagram...",
        applyPipelineOutputs
      );
    });
    document.getElementById("toggleMermaidSourceBtn")?.addEventListener("click", () => {
      document.getElementById("mermaidSourcePanel")?.classList.toggle("hidden");
    });
    document.getElementById("downloadSvgBtn")?.addEventListener("click", () => {
      window.CodeWalkFlowchart.downloadSvg();
    });
    document.getElementById("copyMermaidBtn")?.addEventListener("click", () => {
      navigator.clipboard?.writeText(window.CodeWalkFlowchart.getMermaidCode());
      window.CodeWalkRobot.setState("success", "Copied Mermaid syntax to clipboard.");
    });
    document.getElementById("flowStepPrevBtn")?.addEventListener("click", () => window.CodeWalkVisualizer.prevStep());
    document.getElementById("flowStepNextBtn")?.addEventListener("click", () => window.CodeWalkVisualizer.nextStep());

    // Debugger view controls
    document.getElementById("runDebugBtn")?.addEventListener("click", () => {
      const bugNote = document.getElementById("debugContextInput")?.value?.trim() || null;
      runAction(
        "debug",
        () => window.CodeWalkAPI.debug(getEditorPayload({ user_question: bugNote })),
        "Scanning code for syntax and logic bugs...",
        applyPipelineOutputs
      );
    });
    document.getElementById("applyFixBtn")?.addEventListener("click", () => {
      if (state.latestDebug?.corrected_code) {
        window.CodeWalkEditor.setCode(state.latestDebug.corrected_code);
        window.CodeWalkRobot.setState("success", "Applied suggested fix to editor.");
        switchView("analyzer");
      }
    });
    document.getElementById("copyCorrectedBtn")?.addEventListener("click", () => {
      if (state.latestDebug?.corrected_code) {
        navigator.clipboard?.writeText(state.latestDebug.corrected_code);
        window.CodeWalkRobot.setState("success", "Copied corrected code to clipboard.");
      }
    });

    // History view controls
    document.getElementById("refreshHistoryBtn")?.addEventListener("click", () => window.CodeWalkHistory.refresh());
    document.getElementById("historySearchInput")?.addEventListener("input", () => window.CodeWalkHistory.render());
    document.getElementById("historyLangFilter")?.addEventListener("change", () => window.CodeWalkHistory.render());

    window.CodeWalkHistory.setOnLoad((entry) => {
      state.language = entry.language;
      state.filename = entry.title;
      document.getElementById("languageSelect").value = entry.language;
      document.getElementById("editorFileLabel").textContent = entry.title;
      window.CodeWalkEditor.setLanguage(entry.language);
      window.CodeWalkEditor.setCode(entry.code);
      if (entry.analysis_payload) {
        state.latestResponse = entry.analysis_payload;
        applyPipelineOutputs(entry.analysis_payload);
      }
      window.CodeWalkRobot.setState("speaking", `Loaded saved session "${entry.title}".`);
      switchView("analyzer");
    });

    // Settings controls
    document.getElementById("settingProviderSelect")?.addEventListener("change", (ev) => {
      populateModelSelect(ev.target.value, "");
    });

    document.getElementById("settingsForm")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const backendUrl = document.getElementById("settingBackendUrl").value.trim();
      window.CodeWalkAPI.setBaseUrl(backendUrl);

      const provider = document.getElementById("settingProviderSelect").value;
      const customModel = document.getElementById("settingCustomModel").value.trim();
      const model = customModel || document.getElementById("settingModelSelect").value;

      const payload = {
        ai_provider: provider,
        model,
        auto_save_history: document.getElementById("settingAutoSave").checked,
        show_line_numbers: document.getElementById("settingLineNumbers").checked,
        reduced_motion: document.getElementById("settingReducedMotion").checked,
        execution_speed_ms: Number(document.getElementById("vizSpeedRange")?.value || 800),
      };

      try {
        const res = await window.CodeWalkAPI.saveSettings(payload);
        state.preferences = { ...state.preferences, ...(res.preferences || payload) };
        applyPreferencesToUI();
        await checkBackendHealth();
        window.CodeWalkRobot.setState("success", "Preferences saved.");
      } catch (err) {
        window.CodeWalkRobot.setState("error", err.message);
        showAlert(err.message, true);
      }
    });

    document.getElementById("apiKeyForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const input = document.getElementById("apiKeyInput");
      const outEl = document.getElementById("connectionTestResult");
      const key = (input.value || "").trim();
      if (!key) {
        window.CodeWalkRobot.setState("error", "Paste your API key first, then press Save Key.");
        return;
      }
      try {
        window.CodeWalkRobot.setState("thinking", "Saving your key and testing it...");
        await window.CodeWalkAPI.saveApiKey({ provider: document.getElementById("settingProviderSelect").value, api_key: key });
        input.value = "";
        const res = await window.CodeWalkAPI.testConnection();
        if (outEl) outEl.textContent = res.message;
        window.CodeWalkRobot.setState(res.connected ? "success" : "error", res.connected ? "Key saved and working. Let's go!" : res.message);
        await checkBackendHealth();
        await loadSettingsPanel();
      } catch (err) {
        if (outEl) outEl.textContent = err.message;
        window.CodeWalkRobot.setState("error", err.message);
        showAlert(err.message, true);
      }
    });

    const voiceBox = document.getElementById("settingVoice");
    if (voiceBox && window.CodeWalkVoice) {
      voiceBox.checked = window.CodeWalkVoice.isEnabled();
      voiceBox.addEventListener("change", () => window.CodeWalkVoice.setEnabled(voiceBox.checked));
    }
    document.getElementById("voiceTestBtn")?.addEventListener("click", () => {
      if (!window.CodeWalkVoice?.isSupported()) { showAlert("This browser has no speech support. Try Chrome or Edge.", true); return; }
      window.CodeWalkVoice.setEnabled(true);
      if (voiceBox) voiceBox.checked = true;
    });

    document.getElementById("testConnectionBtn")?.addEventListener("click", async () => {
      const outEl = document.getElementById("connectionTestResult");
      window.CodeWalkRobot.setState("thinking", "Testing AI provider connection...");
      try {
        const res = await window.CodeWalkAPI.testConnection();
        if (outEl) outEl.textContent = res.message;
        window.CodeWalkRobot.setState(res.connected ? "success" : "error", res.message);
      } catch (err) {
        if (outEl) outEl.textContent = err.message;
        window.CodeWalkRobot.setState("error", err.message);
      }
    });
  }

  function escapeHtml(text) {
    return String(text || "").replace(/[&<>"']/g, (ch) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[ch]));
  }

  async function bootstrap() {
    renderAgentPipeline([]);
    wireEvents();
    setupFileUpload();

    const defaultSample = SAMPLES[0];
    state.language = defaultSample.language;
    state.filename = defaultSample.filename;
    document.getElementById("editorFileLabel").textContent = defaultSample.filename;

    window.CodeWalkEditor.init(defaultSample.code, () => {
      if (state.busy) return;
      window.CodeWalkRobot.setState("listening", "Editing code — click Analyze when ready.");
      if (state.listeningDebounce) window.clearTimeout(state.listeningDebounce);
      state.listeningDebounce = window.setTimeout(() => {
        if (!state.busy && window.CodeWalkRobot.getState() === "listening") {
          window.CodeWalkRobot.setState("idle", "Ready to analyze or trace your code.");
        }
      }, 2200);
    });

    await checkBackendHealth();
    await loadSettingsPanel();
    applyPreferencesToUI();
    await window.CodeWalkHistory.refresh();
  }

  document.addEventListener("DOMContentLoaded", bootstrap);
})();
