/* CodeWalk AI Backend API Client */

window.CodeWalkAPI = (() => {
  const STORAGE_KEY = "codewalk_backend_url";

  function getDefaultBaseUrl() {
  const saved = localStorage.getItem(STORAGE_KEY);
  if (saved) return saved.replace(/\/+$/, "");

  const isLocal = ["localhost", "127.0.0.1"].includes(
    window.location.hostname
  );

  if (isLocal) {
    return window.location.port === "8000"
      ? window.location.origin
      : "http://127.0.0.1:8000";
  }

  return window.location.origin;
}

  function setBaseUrl(url) {
    const clean = (url || "").trim().replace(/\/+$/, "");
    if (clean) {
      localStorage.setItem(STORAGE_KEY, clean);
    } else {
      localStorage.removeItem(STORAGE_KEY);
    }
  }

  async function request(path, options = {}) {
    const base = getDefaultBaseUrl();
    const url = `${base}${path}`;
    const config = {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    };

    let response;
    try {
      response = await fetch(url, config);
    } catch (err) {
      throw new Error(`Cannot reach backend at ${base}. Ensure FastAPI is running.`);
    }

    let data = null;
    try {
      data = await response.json();
    } catch (_) {
      data = null;
    }

    if (!response.ok) {
      const detail = (data && (data.detail || data.message)) || `HTTP ${response.status}`;
      throw new Error(detail);
    }
    return data;
  }

  return {
    getBaseUrl: getDefaultBaseUrl,
    setBaseUrl,
    health: () => request("/api/health"),
    analyze: (payload) => request("/api/analyze", { method: "POST", body: JSON.stringify(payload) }),
    explain: (payload) => request("/api/explain", { method: "POST", body: JSON.stringify(payload) }),
    execute: (payload) => request("/api/execute", { method: "POST", body: JSON.stringify(payload) }),
    flowchart: (payload) => request("/api/flowchart", { method: "POST", body: JSON.stringify(payload) }),
    debug: (payload) => request("/api/debug", { method: "POST", body: JSON.stringify(payload) }),
    listHistory: () => request("/api/history"),
    createHistory: (payload) => request("/api/history", { method: "POST", body: JSON.stringify(payload) }),
    deleteHistory: (id) => request(`/api/history/${id}`, { method: "DELETE" }),
    getSettings: () => request("/api/settings"),
    saveSettings: (payload) => request("/api/settings", { method: "POST", body: JSON.stringify(payload) }),
    saveApiKey: (payload) => request("/api/settings/api-key", { method: "POST", body: JSON.stringify(payload) }),
    testConnection: () => request("/api/settings/test-connection", { method: "POST" }),
  };
})();
