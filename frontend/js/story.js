/* Story narrator: turns raw trace steps into short, plain-English sentences (works offline). */

window.CodeWalkStory = (() => {
  const esc = (s) =>
    String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const show = (v) => (typeof v === "string" ? v : JSON.stringify(v));
  const code = (v) => `<code>${esc(show(v))}</code>`;

  /* What is the computer ABOUT to do with this line? (trace "line" events fire before the line runs) */
  function describeLine(raw) {
    const t = (raw || "").trim();
    if (!t) return { icon: "⏭️", kind: "skip", say: "An empty line. Nothing to do here." };
    if (/^(#|\/\/|\/\*|\*)/.test(t)) return { icon: "💬", kind: "note", say: "This is just a note for humans. The computer skips it." };
    let m;
    if ((m = t.match(/^def\s+(\w+)/)) || (m = t.match(/^function\s+(\w+)/)))
      return { icon: "📖", kind: "def", say: `Writing down a recipe called ${code(m[1])}. It will only run when someone calls it.` };
    if ((m = t.match(/^for\s+(.+?)\s+in\s+(.+?):?$/)))
      return { icon: "🔁", kind: "loop", say: `Starting a loop. For every item in ${code(m[2])}, the computer will pick it up as ${code(m[1])} and repeat the lines inside.` };
    if (/^for\b/.test(t)) return { icon: "🔁", kind: "loop", say: "Starting a loop. The lines inside will repeat." };
    if ((m = t.match(/^while\s+(.+?):?\s*\{?$/)))
      return { icon: "🔁", kind: "loop", say: `Checking: is ${code(m[1])} still true? If yes, go around the loop again.` };
    if ((m = t.match(/^(?:elif|else if)\s*\(?(.+?)\)?:?\s*\{?$/)))
      return { icon: "❓", kind: "if", say: `Another question: is ${code(m[1])} true?` };
    if ((m = t.match(/^if\s*\(?(.+?)\)?:?\s*\{?$/)))
      return { icon: "❓", kind: "if", say: `Asking a yes/no question: is ${code(m[1])} true? If yes, the lines under it run.` };
    if (/^else\b/.test(t)) return { icon: "↪️", kind: "if", say: "The earlier answer was no, so the computer takes this other path." };
    if ((m = t.match(/^return\b\s*(.*)$/)))
      return { icon: "🎁", kind: "return", say: m[1] ? `Done! The function hands back ${code(m[1])} to whoever called it.` : "Done! The function ends here." };
    if ((m = t.match(/^(?:print|console\.log|System\.out\.println|printf|cout)\s*[(<]?(.*)$/)))
      return { icon: "🖨️", kind: "print", say: `Showing something on the screen: ${code(m[1].replace(/[)\s;]+$/, ""))}` };
    if (/^(?:import|from|#include|using)\b/.test(t)) return { icon: "🧰", kind: "import", say: "Borrowing some ready-made tools to use later." };
    if ((m = t.match(/^(?:(?:let|const|var|int|float|double|char|long|string|String|auto)\s+)?(\w+)\s*(\+=|-=|\*=|\/=|=)\s*(.+?);?$/)) && !/^(==)/.test(m[2])) {
      const [, name, op, val] = m;
      if (op === "=") return { icon: "📦", kind: "assign", say: `Putting ${code(val)} into the box named ${code(name)}.` };
      return { icon: "📦", kind: "assign", say: `Updating the box ${code(name)} using ${code(op)} ${code(val)}.` };
    }
    if (/\w+\s*\(.*\)/.test(t)) return { icon: "📞", kind: "call", say: `Calling a function: ${code(t.replace(/;$/, ""))}` };
    return { icon: "▶️", kind: "line", say: `Running: ${code(t)}` };
  }

  /* Plain-English list of what the PREVIOUS line changed. */
  function describeChanges(step, prev) {
    const out = [];
    if (!step) return out;
    const before = (prev && prev.variables) || {};
    (step.changed_variables || []).forEach((name) => {
      if (!(name in step.variables)) return;
      if (name in before) out.push(`Box ${code(name)} changed from ${code(before[name])} to ${code(step.variables[name])}.`);
      else out.push(`A new box ${code(name)} was made. It holds ${code(step.variables[name])}.`);
    });
    if (prev && prev.stdout_snapshot !== undefined && step.stdout_snapshot.length > (prev.stdout_snapshot || "").length) {
      const added = step.stdout_snapshot.slice((prev.stdout_snapshot || "").length).trim();
      if (added) out.push(`The screen now shows: ${code(added.slice(0, 80))}`);
    }
    return out;
  }

  function narrate(step, prev, lineText) {
    if (!step) return null;
    const fn = step.function_name && step.function_name !== "<module>" ? step.function_name : null;
    const happened = describeChanges(step, prev);

    if (step.event === "call") {
      const args = Object.entries(step.variables || {}).map(([k, v]) => `${k} = ${show(v)}`).join(", ");
      return {
        icon: "📞",
        kind: "call",
        headline: `Jumping into ${fn || "the function"}`,
        happened,
        next: `The computer walks into the recipe ${code(fn || "function")}${args ? ` carrying ${code(args)}` : ""}.`,
      };
    }
    if (step.event === "return") {
      const val = (step.note || "").replace(/^Returning\s*/, "");
      return {
        icon: "🎁",
        kind: "return",
        headline: `${fn || "The function"} is finished`,
        happened,
        next: val ? `It hands back ${code(val)} and the computer goes back to where it came from.` : "It goes back to where it came from.",
      };
    }
    if (step.event === "exception") {
      return {
        icon: "💥",
        kind: "error",
        headline: "Oops, something went wrong",
        happened,
        next: `The program stopped because of this problem: ${code(step.note || "error")}`,
      };
    }

    const d = describeLine(lineText);
    const loopKey = `line_${step.line}`;
    const rounds = step.loop_iterations && step.loop_iterations[loopKey];
    const headlines = {
      assign: "Saving a value",
      loop: rounds ? `Loop round ${rounds}` : "Loop",
      if: "Making a choice",
      print: "Showing a message",
      def: "Learning a new recipe",
      return: "Giving an answer back",
      call: "Calling a function",
      import: "Getting tools",
      note: "Reading a note",
      skip: "Skipping a blank line",
      line: "Next step",
    };
    return { icon: d.icon, kind: d.kind, headline: headlines[d.kind] || "Next step", happened, next: d.say };
  }

  function toHtml(n, stepNo, total) {
    if (!n) return "";
    const happened = n.happened.length
      ? `<div class="story-happened"><span class="story-tag">Just happened</span>${n.happened.map((h) => `<p>${h}</p>`).join("")}</div>`
      : "";
    return `
      <div class="story-head story-${n.kind}">
        <span class="story-icon">${n.icon}</span>
        <div>
          <div class="story-step">Step ${stepNo} of ${total}</div>
          <div class="story-title">${esc(n.headline)}</div>
        </div>
      </div>
      ${happened}
      <div class="story-next"><span class="story-tag">Now the computer…</span><p>${n.next}</p></div>`;
  }

  function plainText(n) {
    const tmp = document.createElement("div");
    tmp.innerHTML = n.next;
    return tmp.textContent;
  }

  return { narrate, toHtml, describeLine, plainText };
})();
