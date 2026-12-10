/* Monaco Editor Wrapper with Fallback & Active Line Highlighting */

window.CodeWalkEditor = (() => {
  let editor = null;
  let useFallback = false;
  let currentLang = "python";
  let lineDecorations = [];
  let onChangeCallback = null;
  let pendingCode = "";

  const MONACO_LANG_MAP = {
    python: "python",
    javascript: "javascript",
    c: "c",
    cpp: "cpp",
    java: "java",
  };

  function getFallbackEl() {
    return document.getElementById("fallbackEditor");
  }

  function init(initialCode, onChange) {
    pendingCode = initialCode || "";
    onChangeCallback = onChange || null;

    if (typeof window.require !== "function") {
      activateFallback();
      return;
    }

    window.require.config({
      paths: { vs: "https://cdnjs.cloudflare.com/ajax/libs/monaco-editor/0.52.2/min/vs" },
    });

    window.require(
      ["vs/editor/editor.main"],
      () => {
        monaco.editor.defineTheme("codewalk-dark", {
          base: "vs-dark",
          inherit: true,
          rules: [
            { token: "comment", foreground: "64748b", fontStyle: "italic" },
            { token: "keyword", foreground: "00e5ff", fontStyle: "bold" },
            { token: "string", foreground: "67e8f9" },
            { token: "number", foreground: "38bdf8" },
            { token: "type", foreground: "7dd3fc" },
          ],
          colors: {
            "editor.background": "#060a10",
            "editor.foreground": "#eef4fb",
            "editor.lineHighlightBackground": "#0f1c2e",
            "editorCursor.foreground": "#00e5ff",
            "editor.selectionBackground": "#00e5ff30",
            "editorLineNumber.foreground": "#475569",
            "editorLineNumber.activeForeground": "#00e5ff",
          },
        });

        const host = document.getElementById("monacoContainer");
        editor = monaco.editor.create(host, {
          value: pendingCode,
          language: MONACO_LANG_MAP[currentLang] || "python",
          theme: "codewalk-dark",
          automaticLayout: true,
          fontFamily: "JetBrains Mono, Consolas, monospace",
          fontSize: 13.5,
          minimap: { enabled: false },
          scrollBeyondLastLine: false,
          padding: { top: 12, bottom: 12 },
          lineNumbers: "on",
          roundedSelection: true,
        });

        editor.onDidChangeModelContent(() => {
          if (onChangeCallback) onChangeCallback(getCode());
        });

        editor.onDidChangeCursorPosition((ev) => {
          const badge = document.getElementById("cursorPosBadge");
          if (badge) {
            badge.textContent = `Ln ${ev.position.lineNumber}, Col ${ev.position.column}`;
          }
        });
      },
      () => {
        activateFallback();
      }
    );
  }

  function activateFallback() {
    useFallback = true;
    const host = document.getElementById("monacoContainer");
    const fb = getFallbackEl();
    if (host) host.classList.add("hidden");
    if (fb) {
      fb.classList.remove("hidden");
      fb.value = pendingCode;
      fb.addEventListener("input", () => {
        if (onChangeCallback) onChangeCallback(fb.value);
      });
    }
  }

  function getCode() {
    if (editor) return editor.getValue();
    const fb = getFallbackEl();
    return fb ? fb.value : pendingCode;
  }

  function setCode(code) {
    pendingCode = code || "";
    if (editor) {
      editor.setValue(pendingCode);
    } else if (useFallback && getFallbackEl()) {
      getFallbackEl().value = pendingCode;
    }
  }

  function setLanguage(lang) {
    currentLang = lang || "python";
    if (editor && window.monaco) {
      const model = editor.getModel();
      if (model) {
        monaco.editor.setModelLanguage(model, MONACO_LANG_MAP[currentLang] || "plaintext");
      }
    }
  }

  function setLineNumbers(show) {
    if (editor) {
      editor.updateOptions({ lineNumbers: show ? "on" : "off" });
    }
  }

  function highlightLine(lineNumber) {
    if (!editor || !window.monaco) return;
    if (!lineNumber || lineNumber < 1) {
      lineDecorations = editor.deltaDecorations(lineDecorations, []);
      return;
    }
    lineDecorations = editor.deltaDecorations(lineDecorations, [
      {
        range: new monaco.Range(lineNumber, 1, lineNumber, 1),
        options: {
          isWholeLine: true,
          className: "cw-active-editor-line",
          glyphMarginClassName: "cw-active-editor-glyph",
        },
      },
    ]);
    editor.revealLineInCenter(lineNumber);
  }

  return {
    init,
    getCode,
    setCode,
    setLanguage,
    setLineNumbers,
    highlightLine,
  };
})();
