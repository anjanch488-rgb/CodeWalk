/* Visual polish: hero demo loop, cursor spotlight on cards, metric bump. Purely cosmetic. */

(() => {
  const reduced = () =>
    document.body.classList.contains("reduced-motion") ||
    (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  /* ---- Hero demo: a tiny looping lesson ---- */
  const DEMO_CODE = ["total = 0", "for i in [1, 2, 3]:", "    total = total + i", "print(total)"];
  const FRAMES = [
    { line: 0, vars: {}, say: "📦 Make a box called <b>total</b> and put 0 in it." },
    { line: 1, vars: { total: 0 }, say: "🔁 Start a loop. Take the first number from the list." },
    { line: 2, vars: { total: 0, i: 1 }, say: "➕ Add <b>i</b> to <b>total</b>. 0 + 1 = 1", changed: "total" },
    { line: 1, vars: { total: 1, i: 1 }, say: "🔁 Round two. Pick up the next number." },
    { line: 2, vars: { total: 1, i: 2 }, say: "➕ 1 + 2 = 3. The box now holds 3.", changed: "total" },
    { line: 1, vars: { total: 3, i: 2 }, say: "🔁 Last round. Pick up 3." },
    { line: 2, vars: { total: 3, i: 3 }, say: "➕ 3 + 3 = 6. Done adding!", changed: "total" },
    { line: 3, vars: { total: 6, i: 3 }, say: "🖨️ Show the answer on the screen: <b>6</b> 🎉" },
  ];

  function initHeroDemo() {
    const codeEl = document.getElementById("demoCode");
    const boxesEl = document.getElementById("demoBoxes");
    const sayEl = document.getElementById("demoSay");
    if (!codeEl || !boxesEl || !sayEl) return;

    codeEl.innerHTML = DEMO_CODE.map(
      (l, i) => `<div class="demo-line" data-i="${i}"><span>${i + 1}</span><code>${l.replace(/ /g, "&nbsp;")}</code></div>`
    ).join("");

    let idx = 0;
    const render = () => {
      const f = FRAMES[idx];
      codeEl.querySelectorAll(".demo-line").forEach((el) => el.classList.toggle("on", Number(el.dataset.i) === f.line));
      boxesEl.innerHTML = Object.entries(f.vars)
        .map(([k, v]) => `<div class="demo-box${f.changed === k ? " pop" : ""}"><small>${k}</small><b>${v}</b></div>`)
        .join("") || '<div class="demo-empty">no boxes yet</div>';
      sayEl.innerHTML = f.say;
      sayEl.classList.remove("swap");
      void sayEl.offsetWidth;
      sayEl.classList.add("swap");
      if (window.CodeWalkRobot && idx === 0 && window.CodeWalkRobot.getState() === "idle") {
        // gentle hello at the start of every cycle (only while the robot is idle)
        window.CodeWalkRobot.setState("idle");
      }
      idx = (idx + 1) % FRAMES.length;
    };
    render();
    setInterval(() => {
      if (!document.hidden && !reduced() && document.getElementById("view-dashboard")?.classList.contains("active")) render();
    }, 1700);
  }

  /* ---- Cursor spotlight on panels ---- */
  function initSpotlight() {
    document.addEventListener(
      "pointermove",
      (e) => {
        if (reduced()) return;
        const card = e.target.closest && e.target.closest(".glass-panel, .sample-card, .metric-card");
        if (!card) return;
        const r = card.getBoundingClientRect();
        card.style.setProperty("--mx", `${e.clientX - r.left}px`);
        card.style.setProperty("--my", `${e.clientY - r.top}px`);
      },
      { passive: true }
    );
  }

  /* ---- Metric numbers bump when they change ---- */
  function initMetricBump() {
    document.querySelectorAll(".metric-value").forEach((el) => {
      new MutationObserver(() => {
        el.classList.remove("bump");
        void el.offsetWidth;
        el.classList.add("bump");
      }).observe(el, { childList: true, characterData: true, subtree: true });
    });
  }

  function init() {
    initHeroDemo();
    initSpotlight();
    initMetricBump();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
