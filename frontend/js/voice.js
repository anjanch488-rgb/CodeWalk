/* WALK-E's cute voice: browser speech synthesis (high pitch) + a little "bloop" chirp. No server needed. */

window.CodeWalkVoice = (() => {
  const KEY = "codewalk_voice_on";
  const PREFERRED = [/samantha/i, /zira/i, /aria/i, /jenny/i, /karen/i, /tessa/i, /moira/i, /google uk english female/i, /google us english/i, /female/i];

  const synth = "speechSynthesis" in window ? window.speechSynthesis : null;
  let enabled = true;
  let voice = null;
  let speaking = false;
  let waiters = [];
  let audioCtx = null;

  try { enabled = localStorage.getItem(KEY) !== "0"; } catch (_) {}

  function pickVoice() {
    if (!synth) return;
    const voices = synth.getVoices().filter((v) => /^en/i.test(v.lang));
    if (!voices.length) return;
    for (const re of PREFERRED) {
      const hit = voices.find((v) => re.test(v.name));
      if (hit) { voice = hit; return; }
    }
    voice = voices[0];
  }
  if (synth) {
    pickVoice();
    synth.addEventListener && synth.addEventListener("voiceschanged", pickVoice);
  }

  function chirp() {
    try {
      audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
      const t = audioCtx.currentTime;
      [[660, 0], [990, 0.09]].forEach(([f, d]) => {
        const o = audioCtx.createOscillator();
        const g = audioCtx.createGain();
        o.type = "sine";
        o.frequency.setValueAtTime(f, t + d);
        o.frequency.exponentialRampToValueAtTime(f * 1.35, t + d + 0.08);
        g.gain.setValueAtTime(0.0001, t + d);
        g.gain.exponentialRampToValueAtTime(0.07, t + d + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, t + d + 0.1);
        o.connect(g).connect(audioCtx.destination);
        o.start(t + d);
        o.stop(t + d + 0.12);
      });
    } catch (_) {}
  }

  function clean(text) {
    return String(text || "")
      .replace(/[\u{1F000}-\u{1FFFF}\u{2600}-\u{27BF}\u{FE0F}]/gu, "")
      .replace(/`/g, "")
      .replace(/\bL(\d+)\b/g, "line $1")
      .replace(/[=]+/g, " equals ")
      .replace(/\s*\+\s*/g, " plus ")
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, 220);
  }

  function setTalking(on) {
    speaking = on;
    document.getElementById("robotWidget")?.classList.toggle("is-talking", on);
    if (!on) {
      const w = waiters; waiters = [];
      w.forEach((r) => r());
    }
  }

  function speak(text, { chirpFirst = true } = {}) {
    if (!enabled || !synth) return;
    const line = clean(text);
    if (!line) return;
    try {
      synth.cancel();
      if (chirpFirst) chirp();
      const u = new SpeechSynthesisUtterance(line);
      if (voice) u.voice = voice;
      u.lang = voice ? voice.lang : "en-US";
      u.pitch = 1.75;   // cute, higher voice
      u.rate = 1.05;
      u.volume = 1;
      u.onstart = () => setTalking(true);
      u.onend = () => setTalking(false);
      u.onerror = () => setTalking(false);
      setTimeout(() => synth.speak(u), chirpFirst ? 160 : 0);
    } catch (_) {
      setTalking(false);
    }
  }

  /* Resolves when WALK-E stops talking (or right away if silent). Used to pace the step player. */
  function whenIdle(maxMs = 9000) {
    if (!enabled || !synth) return Promise.resolve();
    return new Promise((resolve) => {
      const start = Date.now();
      const check = () => {
        if (!speaking && !synth.pending && !synth.speaking && Date.now() - start > 350) resolve();
        else if (Date.now() - start > maxMs) { resolve(); }
        else setTimeout(check, 120);
      };
      setTimeout(check, 200);
    });
  }

  function stop() { if (synth) synth.cancel(); setTalking(false); }

  function setEnabled(on) {
    enabled = Boolean(on);
    try { localStorage.setItem(KEY, enabled ? "1" : "0"); } catch (_) {}
    if (!enabled) stop();
    syncButton();
    if (enabled) speak("Hi! I am Walk-E. I will explain your code in simple words.");
  }

  function syncButton() {
    const btn = document.getElementById("robotVoiceBtn");
    if (!btn) return;
    btn.textContent = enabled ? "🔊" : "🔇";
    btn.title = enabled ? "Voice on (click to mute)" : "Voice off (click to turn on)";
    btn.setAttribute("aria-pressed", String(enabled));
    btn.classList.toggle("off", !enabled);
    if (!synth) { btn.disabled = true; btn.title = "Your browser has no speech support"; }
  }

  function init() {
    syncButton();
    document.getElementById("robotVoiceBtn")?.addEventListener("click", () => setEnabled(!enabled));
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();

  return { speak, stop, whenIdle, setEnabled, isEnabled: () => enabled, isSupported: () => Boolean(synth) };
})();
