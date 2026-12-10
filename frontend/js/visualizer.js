/* Execution Visualizer Controller */

window.CodeWalkVisualizer = (() => {
  let executionData = null;
  let sourceLines = [];
  let currentIndex = -1;
  let timerId = null;
  let playToken = null;
  let speedMs = 800;
  let onStepChangeCallback = null;

  function setOnStepChange(cb) {
    onStepChangeCallback = cb;
  }

  function setSpeed(ms) {
    speedMs = Math.max(150, Number(ms) || 800);
    const label = document.getElementById("vizSpeedLabel");
    if (label) label.textContent = `${speedMs}ms`;
    if (playToken) {
      pause();
      play();
    }
  }

  function loadTrace(code, execOutput) {
    pause();
    sourceLines = (code || "").split(/\r?\n/);
    executionData = execOutput || null;
    currentIndex = executionData && executionData.steps && executionData.steps.length > 0 ? 0 : -1;

    renderCodeLines();
    renderBanner();
    renderTimeline();
    updateControls();

    if (currentIndex >= 0) {
      applyStep(0);
    } else {
      renderEmptyInspector();
    }
  }

  function renderBanner() {
    const banner = document.getElementById("vizModeBanner");
    if (!banner) return;

    if (!executionData) {
      banner.classList.add("hidden");
      return;
    }

    if (!executionData.supported || executionData.mode !== "sandboxed_python") {
      banner.textContent = executionData.message || "Execution trace is available in static mode only.";
      banner.classList.remove("hidden");
    } else if (executionData.stderr) {
      banner.textContent = `${executionData.message}`;
      banner.classList.remove("hidden");
    } else {
      banner.classList.add("hidden");
    }
  }

  function renderCodeLines() {
    const container = document.getElementById("vizCodeLines");
    if (!container) return;
    container.innerHTML = "";

    sourceLines.forEach((lineText, idx) => {
      const ln = idx + 1;
      const row = document.createElement("div");
      row.className = "viz-line";
      row.dataset.line = String(ln);

      const numSpan = document.createElement("span");
      numSpan.className = "viz-ln";
      numSpan.textContent = String(ln);

      const codeSpan = document.createElement("span");
      codeSpan.textContent = lineText || " ";

      row.appendChild(numSpan);
      row.appendChild(codeSpan);
      container.appendChild(row);
    });
  }

  function renderTimeline() {
    const timeline = document.getElementById("vizHistoryTimeline");
    if (!timeline) return;
    timeline.innerHTML = "";

    const steps = (executionData && executionData.steps) || [];
    if (!steps.length) {
      timeline.innerHTML = '<span class="muted-text">No runtime steps captured.</span>';
      return;
    }

    steps.forEach((step, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "step-chip";
      btn.dataset.stepIndex = String(idx);
      btn.textContent = `${step.step}`;
      btn.title = `Step ${step.step}: line ${step.line} (${step.event})`;
      btn.addEventListener("click", () => {
        pause();
        applyStep(idx);
      });
      timeline.appendChild(btn);
    });
  }

  function applyStep(index) {
    const steps = (executionData && executionData.steps) || [];
    if (!steps.length || index < 0 || index >= steps.length) return;

    currentIndex = index;
    const step = steps[index];

    // Update code line highlight in visualizer & Monaco
    document.querySelectorAll("#vizCodeLines .viz-line").forEach((el) => {
      const isMatch = Number(el.dataset.line) === step.line;
      el.classList.toggle("active-step", isMatch);
      if (isMatch) {
        el.scrollIntoView({ block: "nearest" });
      }
    });
    window.CodeWalkEditor.highlightLine(step.line);

    // Update step chips
    document.querySelectorAll("#vizHistoryTimeline .step-chip").forEach((chip) => {
      chip.classList.toggle("active", Number(chip.dataset.stepIndex) === index);
    });

    // Counter & event badge
    const counter = document.getElementById("vizStepCounter");
    if (counter) counter.textContent = `Step ${index + 1} / ${steps.length}`;
    const evBadge = document.getElementById("vizActiveEventBadge");
    if (evBadge) evBadge.textContent = `Line ${step.line} · ${({line:'running',call:'entering function',return:'leaving function',exception:'error'})[step.event] || step.event}`;

    const metricsBadge = document.getElementById("vizMetricsBadge");
    if (metricsBadge && executionData) {
      metricsBadge.textContent = `${executionData.duration_ms} ms · ${executionData.peak_memory_kb} KB`;
    }

    // Variable boxes (labelled boxes that hold values; changed ones pop)
    const varsEl = document.getElementById("vizVariablesTable");
    if (varsEl) {
      const entries = Object.entries(step.variables || {});
      const prevVars = (index > 0 && steps[index - 1].variables) || {};
      if (!entries.length) {
        varsEl.innerHTML = '<p class="muted-text">No boxes yet. Variables will appear here when the code creates them.</p>';
      } else {
        const changedSet = new Set(step.changed_variables || []);
        varsEl.innerHTML = "";
        varsEl.classList.add("var-boxes");
        entries.forEach(([name, val]) => {
          const isChanged = changedSet.has(name);
          const isNew = isChanged && !(name in prevVars);
          const box = document.createElement("div");
          box.className = `var-box${isChanged ? " changed" : ""}${isNew ? " is-new" : ""}`;
          const label = document.createElement("div");
          label.className = "var-box-name";
          label.textContent = name;
          const value = document.createElement("div");
          value.className = "var-box-value";
          value.textContent = typeof val === "string" ? val : JSON.stringify(val);
          box.appendChild(label);
          box.appendChild(value);
          if (isChanged && !isNew) {
            const was = document.createElement("div");
            was.className = "var-box-was";
            was.textContent = `was ${typeof prevVars[name] === "string" ? prevVars[name] : JSON.stringify(prevVars[name])}`;
            box.appendChild(was);
          }
          varsEl.appendChild(box);
        });
      }
    }

    // Call stack
    const stackEl = document.getElementById("vizCallStack");
    if (stackEl) {
      stackEl.innerHTML = "";
      (step.call_stack || ["<module>"]).slice().reverse().forEach((fn) => {
        const pill = document.createElement("div");
        pill.className = "stack-pill";
        pill.textContent = fn;
        stackEl.appendChild(pill);
      });
    }

    // Loop iterations
    const loopEl = document.getElementById("vizLoopCounts");
    if (loopEl) {
      const loops = Object.entries(step.loop_iterations || {});
      loopEl.innerHTML = "";
      if (!loops.length) {
        loopEl.innerHTML = '<span class="muted-text">No loop iterations yet</span>';
      } else {
        loops.forEach(([k, count]) => {
          const pill = document.createElement("div");
          pill.className = "loop-pill";
          pill.textContent = `${k.replace("line_", "Line ")}: round ${count}`;
          loopEl.appendChild(pill);
        });
      }
    }

    // Stdout / stderr snapshot
    const stdoutEl = document.getElementById("vizStdoutBox");
    if (stdoutEl) {
      const outText = step.stdout_snapshot || "";
      const errText = executionData && executionData.stderr && index === steps.length - 1
        ? `\n[stderr]\n${executionData.stderr}`
        : "";
      stdoutEl.textContent = (outText + errText).trim() || "(no output at this step)";
    }

    // Story: short plain-English narration of this step
    const narrativeEl = document.getElementById("vizNarrativeBox");
    const story = window.CodeWalkStory
      ? window.CodeWalkStory.narrate(step, index > 0 ? steps[index - 1] : null, sourceLines[step.line - 1] || "")
      : null;
    if (narrativeEl && story) {
      narrativeEl.innerHTML = window.CodeWalkStory.toHtml(story, index + 1, steps.length);
      narrativeEl.classList.remove("story-pop");
      void narrativeEl.offsetWidth; // restart the entrance animation
      narrativeEl.classList.add("story-pop");
      const spoken = window.CodeWalkStory.plainText(story);
      if (window.CodeWalkRobot) {
        window.CodeWalkRobot.setState(story.kind === "error" ? "error" : "speaking", `${story.icon} ${spoken}`);
      }
    } else if (narrativeEl) {
      narrativeEl.textContent = `Step ${step.step}: line ${step.line}${step.note ? ` — ${step.note}` : ""}`;
    }

    // Progress bar
    const bar = document.getElementById("vizProgressFill");
    if (bar) bar.style.width = `${((index + 1) / steps.length) * 100}%`;

    updateControls();
    if (onStepChangeCallback) onStepChangeCallback(step, index, steps.length);
  }

  function renderEmptyInspector() {
    const counter = document.getElementById("vizStepCounter");
    if (counter) counter.textContent = "Step 0 / 0";
    const varsEl = document.getElementById("vizVariablesTable");
    if (varsEl) varsEl.innerHTML = '<p class="muted-text">Press “Run &amp; Watch” to see the boxes fill up.</p>';
    const stackEl = document.getElementById("vizCallStack");
    if (stackEl) stackEl.innerHTML = '<span class="muted-text">—</span>';
    const loopEl = document.getElementById("vizLoopCounts");
    if (loopEl) loopEl.innerHTML = '<span class="muted-text">—</span>';
    const stdoutEl = document.getElementById("vizStdoutBox");
    if (stdoutEl) {
      stdoutEl.textContent = (executionData && (executionData.stderr || executionData.stdout)) || "(no output yet)";
    }
    const narrativeEl = document.getElementById("vizNarrativeBox");
    if (narrativeEl && executionData) {
      narrativeEl.textContent = executionData.narrative_summary || executionData.message || "";
    }
    if (onStepChangeCallback) onStepChangeCallback(null, -1, 0);
  }

  function updateControls() {
    const steps = (executionData && executionData.steps) || [];
    const hasSteps = steps.length > 0;
    const isPlaying = Boolean(playToken);

    const setDisabled = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.disabled = val;
    };

    setDisabled("vizPlayBtn", !hasSteps || isPlaying);
    setDisabled("vizPauseBtn", !isPlaying);
    setDisabled("vizPrevBtn", !hasSteps || currentIndex <= 0);
    setDisabled("vizNextBtn", !hasSteps || currentIndex >= steps.length - 1);
    setDisabled("vizResetBtn", !hasSteps);
    setDisabled("flowStepPrevBtn", !hasSteps || currentIndex <= 0);
    setDisabled("flowStepNextBtn", !hasSteps || currentIndex >= steps.length - 1);
  }

  function nextStep() {
    const steps = (executionData && executionData.steps) || [];
    if (currentIndex < steps.length - 1) {
      applyStep(currentIndex + 1);
      return true;
    }
    return false;
  }

  function prevStep() {
    if (currentIndex > 0) {
      applyStep(currentIndex - 1);
      return true;
    }
    return false;
  }

  function reset() {
    pause();
    const steps = (executionData && executionData.steps) || [];
    if (steps.length > 0) {
      applyStep(0);
    }
  }

  function play() {
    const steps = (executionData && executionData.steps) || [];
    if (!steps.length || playToken) return;
    if (currentIndex >= steps.length - 1) {
      applyStep(0);
    }
    window.CodeWalkRobot.setState("speaking", "Watch closely. I will explain each step.");
    const token = {};
    playToken = token;
    const tick = async () => {
      if (playToken !== token) return;
      const moved = nextStep();
      if (!moved) {
        pause();
        window.CodeWalkRobot.setState("success", "All done! Press Reset to watch it again.");
        return;
      }
      // let WALK-E finish talking before moving on
      if (window.CodeWalkVoice) await window.CodeWalkVoice.whenIdle();
      if (playToken !== token) return;
      timerId = window.setTimeout(tick, speedMs);
    };
    timerId = window.setTimeout(tick, speedMs);
    updateControls();
  }

  function pause() {
    if (playToken) {
      window.clearTimeout(timerId);
      timerId = null;
      playToken = null;
      if (window.CodeWalkVoice) window.CodeWalkVoice.stop();
      updateControls();
    }
  }

  function getCurrentStep() {
    const steps = (executionData && executionData.steps) || [];
    return currentIndex >= 0 && currentIndex < steps.length ? steps[currentIndex] : null;
  }

  return {
    loadTrace,
    nextStep,
    prevStep,
    play,
    pause,
    reset,
    setSpeed,
    setOnStepChange,
    getCurrentStep,
  };
})();
