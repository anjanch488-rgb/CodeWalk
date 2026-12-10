/* SQLite Code History Manager */

window.CodeWalkHistory = (() => {
  let entries = [];
  let onLoadCallback = null;

  function setOnLoad(cb) {
    onLoadCallback = cb;
  }

  async function refresh() {
    try {
      entries = await window.CodeWalkAPI.listHistory();
      render();
      const dashCount = document.getElementById("dashHistoryMetric");
      if (dashCount) dashCount.textContent = String(entries.length);
      return entries;
    } catch (err) {
      renderError(err.message);
      return [];
    }
  }

  function renderError(message) {
    const list = document.getElementById("historyList");
    if (list) {
      list.innerHTML = `<p class="muted-text">History unavailable: ${escapeHtml(message)}</p>`;
    }
  }

  function render() {
    const list = document.getElementById("historyList");
    const countBadge = document.getElementById("historyCountBadge");
    const query = (document.getElementById("historySearchInput")?.value || "").toLowerCase().trim();
    const langFilter = document.getElementById("historyLangFilter")?.value || "all";

    if (!list) return;

    const filtered = entries.filter((item) => {
      if (langFilter !== "all" && item.language !== langFilter) return false;
      if (!query) return true;
      return (
        item.title.toLowerCase().includes(query) ||
        item.summary.toLowerCase().includes(query) ||
        item.code.toLowerCase().includes(query)
      );
    });

    if (countBadge) countBadge.textContent = `${filtered.length} entr${filtered.length === 1 ? "y" : "ies"}`;

    if (!filtered.length) {
      list.innerHTML = '<p class="muted-text">No saved analyses match your filter yet.</p>';
      return;
    }

    list.innerHTML = "";
    filtered.forEach((entry) => {
      const card = document.createElement("div");
      card.className = "history-card";

      const info = document.createElement("div");
      info.className = "history-card-info";
      const dateStr = new Date(entry.created_at).toLocaleString();
      info.innerHTML = `
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px;">
          <span class="badge badge-cyan">${escapeHtml(entry.language.toUpperCase())}</span>
          <span class="muted-text" style="font-size:0.75rem;">${escapeHtml(dateStr)}</span>
        </div>
        <h4>${escapeHtml(entry.title)}</h4>
        <p>${escapeHtml(entry.summary || "Saved CodeWalk session")}</p>
      `;

      const actions = document.createElement("div");
      actions.className = "toolbar-group";

      const loadBtn = document.createElement("button");
      loadBtn.className = "btn btn-secondary";
      loadBtn.textContent = "Load";
      loadBtn.addEventListener("click", () => {
        if (onLoadCallback) onLoadCallback(entry);
      });

      const delBtn = document.createElement("button");
      delBtn.className = "btn btn-danger";
      delBtn.textContent = "Delete";
      delBtn.addEventListener("click", async () => {
        try {
          await window.CodeWalkAPI.deleteHistory(entry.id);
          window.CodeWalkRobot.setState("success", `Removed history entry #${entry.id}.`);
          await refresh();
        } catch (err) {
          window.CodeWalkRobot.setState("error", err.message);
        }
      });

      actions.appendChild(loadBtn);
      actions.appendChild(delBtn);
      card.appendChild(info);
      card.appendChild(actions);
      list.appendChild(card);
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

  return { refresh, render, setOnLoad };
})();
