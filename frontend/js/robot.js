/* WALK-E robot mascot controller (state is event-driven; scale + cursor tracking are cosmetic) */

window.CodeWalkRobot = (() => {
  const VALID_STATES = new Set([
    "idle",
    "listening",
    "thinking",
    "analyzing",
    "speaking",
    "success",
    "error",
  ]);

  let currentState = "idle";

  function setState(state, message) {
    const widget = document.getElementById("robotWidget");
    const chip = document.getElementById("robotStateChip");
    const msgEl = document.getElementById("robotMessage");
    if (!widget || !chip || !msgEl) return;

    const normalized = VALID_STATES.has(state) ? state : "idle";
    currentState = normalized;
    widget.setAttribute("data-state", normalized);
    chip.textContent = normalized.toUpperCase();

    if (typeof message === "string" && message.trim()) {
      msgEl.textContent = message.trim();
      msgEl.title = message.trim();
      msgEl.scrollTop = 0;
      // Talk for the states where WALK-E has something to say (not for every idle/typing update)
      if (window.CodeWalkVoice && ["speaking", "success", "error"].includes(normalized)) {
        window.CodeWalkVoice.speak(message, { chirpFirst: normalized !== "speaking" });
      }
    }
  }

  function getState() {
    return currentState;
  }

  /* Scale the robot so it fills the stage (robot is ~64 x 100 units tall). */
  function initFit() {
    const widget = document.getElementById("robotWidget");
    const stage = document.getElementById("robotStage");
    if (!widget || !stage) return;

    const fit = () => {
      const w = stage.clientWidth;
      const h = stage.clientHeight;
      if (!w || !h) return;
      const u = Math.max(1.6, Math.min(w / 62, h / 104, 4.4));
      widget.style.setProperty("--u", `${u.toFixed(2)}px`);
    };

    fit();
    if ("ResizeObserver" in window) {
      new ResizeObserver(fit).observe(stage);
    } else {
      window.addEventListener("resize", fit);
    }
  }

  /* Head turns and eyes glance toward the cursor. */
  function initPointerTracking() {
    const widget = document.getElementById("robotWidget");
    if (!widget) return;
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    let frame = 0;
    let lastEvent = null;

    const update = () => {
      frame = 0;
      if (!lastEvent || document.body.classList.contains("reduced-motion")) return;
      const rect = widget.getBoundingClientRect();
      if (!rect.width) return;
      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height * 0.38;
      const clamp = (v) => Math.max(-1, Math.min(1, v));
      const px = clamp((lastEvent.clientX - cx) / (window.innerWidth * 0.5));
      const py = clamp((lastEvent.clientY - cy) / (window.innerHeight * 0.5));
      widget.style.setProperty("--px", px.toFixed(3));
      widget.style.setProperty("--py", py.toFixed(3));
    };

    window.addEventListener(
      "pointermove",
      (e) => {
        lastEvent = e;
        if (!frame) frame = requestAnimationFrame(update);
      },
      { passive: true }
    );
    document.addEventListener("pointerleave", () => {
      widget.style.setProperty("--px", "0");
      widget.style.setProperty("--py", "0");
    });
  }

  function init() {
    initFit();
    initPointerTracking();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }

  return { setState, getState };
})();
