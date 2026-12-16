const state = {
  mode: "analysis",
  model: "",
  topK: 5,
  showFullText: true,
  docNames: [],
  docText: "",
  sections: [],
  chunkCount: 0,
  summary: "",
  analyses: {},
  chatHistory: [],
  comparisonResult: "",
};

const el = (id) => document.getElementById(id);

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderInlineMarkdown(escaped) {
  return escaped
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*(.+?)\*/g, "<em>$1</em>");
}

function renderMarkdown(md) {
  if (!md) return "";
  const lines = String(md).replace(/\r\n/g, "\n").split("\n");
  const html = [];
  let inList = false;

  const closeList = () => {
    if (inList) {
      html.push("</ul>");
      inList = false;
    }
  };

  for (const rawLine of lines) {
    const line = rawLine.trimEnd();
    const trimmed = line.trim();

    if (!trimmed) {
      closeList();
      continue;
    }

    if (trimmed === "---" || trimmed === "***") {
      closeList();
      html.push("<hr />");
      continue;
    }

    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      closeList();
      const level = headingMatch[1].length;
      html.push(`<h${level}>${renderInlineMarkdown(escapeHtml(headingMatch[2]))}</h${level}>`);
      continue;
    }

    if (trimmed.startsWith("> ")) {
      closeList();
      html.push(
        `<blockquote>${renderInlineMarkdown(escapeHtml(trimmed.slice(2)))}</blockquote>`
      );
      continue;
    }

    const listMatch = trimmed.match(/^(?:[-*+]|\d+\.)\s+(.+)$/);
    if (listMatch) {
      if (!inList) {
        html.push("<ul>");
        inList = true;
      }
      html.push(`<li>${renderInlineMarkdown(escapeHtml(listMatch[1]))}</li>`);
      continue;
    }

    closeList();
    html.push(`<p>${renderInlineMarkdown(escapeHtml(trimmed))}</p>`);
  }

  closeList();
  return html.join("\n");
}

function showBanner(message, isError = false) {
  const banner = el("alert-banner");
  if (!message) {
    banner.classList.add("hidden");
    banner.textContent = "";
    banner.classList.remove("error");
    return;
  }
  banner.textContent = message;
  banner.classList.toggle("error", isError);
  banner.classList.remove("hidden");
}

async function apiJson(url, options = {}) {
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`);
  }
  return data;
}

function updateHeaderStatus() {
  const pill = el("status-pill");
  if (state.mode === "analysis" && state.docText) {
    pill.textContent = `${state.docNames.length} file(s) · ${state.sections.length} section(s) · ${state.chunkCount} RAG chunks`;
    pill.classList.remove("hidden");
  } else {
    pill.classList.add("hidden");
  }
  el("active-model-meta").textContent = state.model;
}

function renderDocumentReader() {
  const text = state.docText;
  el("doc-char-meta").textContent = `${text.length.toLocaleString()} chars`;
  if (state.showFullText || text.length <= 2500) {
    el("doc-reader-body").textContent = text;
  } else {
    el("doc-reader-body").textContent =
      text.slice(0, 2500) + "\n\n... (enable 'Show Full Extracted Text' in sidebar)";
  }
}

function renderSummary() {
  const container = el("summary-output");
  if (state.summary) {
    container.innerHTML = renderMarkdown(state.summary);
  } else {
    container.innerHTML =
      '<p class="muted-text">Generate a structured overview of parties, key clauses, and dates.</p>';
  }
}

function renderAnalyses() {
  const container = el("legal-output");
  const labels = {
    entities: "Key Parties, Dates & Governing Law",
    risks: "Risks & Red Flags",
    obligations: "Obligations & Deadlines",
  };

  const entries = Object.entries(labels).filter(([k]) => Boolean(state.analyses[k]));
  if (!entries.length) {
    container.innerHTML =
      '<p class="muted-text">Select an analysis above to inspect entities, risks, or obligations.</p>';
    return;
  }

  container.innerHTML = entries
    .map(
      ([key, heading]) => `
      <details class="expander" open>
        <summary>${escapeHtml(heading)}</summary>
        <div class="expander-body markdown-body">${renderMarkdown(state.analyses[key])}</div>
      </details>
    `
    )
    .join("");
}

function renderChat() {
  const box = el("chat-box");
  if (!state.chatHistory.length) {
    box.innerHTML =
      '<p class="muted-text">Ask a question below. Answers retrieve the most relevant passages and cite page numbers.</p>';
    return;
  }

  box.innerHTML = state.chatHistory
    .map((turn) => {
      const roleClass = turn.role === "user" ? "user" : "assistant";
      const roleLabel = turn.role === "user" ? "You" : "Assistant";
      const sources = Array.isArray(turn.sources) ? turn.sources : [];
      const sourcesHtml = sources.length
        ? `
        <details class="sources-details">
          <summary>Retrieved sources (${sources.length})</summary>
          ${sources
            .map(
              (src) => `
              <div class="source-item">
                <strong>${escapeHtml(src.source)} | Page ${escapeHtml(src.page)}</strong>
                <span class="pane-meta">(score ${escapeHtml(src.score)})</span>
                <div class="source-excerpt">${escapeHtml(src.excerpt)}</div>
              </div>
            `
            )
            .join("")}
        </details>`
        : "";

      return `
        <div class="chat-msg ${roleClass}">
          <div class="chat-role">${roleLabel}</div>
          <div class="markdown-body">${renderMarkdown(turn.content)}</div>
          ${sourcesHtml}
        </div>
      `;
    })
    .join("");

  box.scrollTop = box.scrollHeight;
}

async function refreshExportPreview() {
  const hasExportable = Boolean(
    state.summary || Object.keys(state.analyses).length || state.chatHistory.length
  );
  el("export-empty").classList.toggle("hidden", hasExportable);
  el("export-ready").classList.toggle("hidden", !hasExportable);

  if (!hasExportable) {
    el("export-preview").innerHTML = "";
    return;
  }

  try {
    const data = await apiJson("/api/export/markdown", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        doc_names: state.docNames,
        summary: state.summary,
        analyses: state.analyses,
        chat_history: state.chatHistory,
      }),
    });
    el("export-preview").innerHTML = renderMarkdown(data.markdown);
  } catch (err) {
    showBanner(err.message, true);
  }
}

function renderAnalysisWorkspace() {
  const hasDoc = Boolean(state.docText && state.docText.trim());
  el("analysis-empty").classList.toggle("hidden", hasDoc);
  el("workbench").classList.toggle("hidden", !hasDoc);

  updateHeaderStatus();
  if (hasDoc) {
    renderDocumentReader();
    renderSummary();
    renderAnalyses();
    renderChat();
    refreshExportPreview();
  }
}

function renderFileChips(names) {
  const list = el("uploaded-file-list");
  if (!names.length) {
    list.classList.add("hidden");
    list.innerHTML = "";
    return;
  }
  list.innerHTML = names.map((n) => `<span class="file-chip">${escapeHtml(n)}</span>`).join("");
  list.classList.remove("hidden");
}

async function handleFilesUpload(fileList) {
  const files = Array.from(fileList || []);
  if (!files.length) return;

  const totalBytes = files.reduce((acc, f) => acc + f.size, 0);
  if (totalBytes > 4.2 * 1024 * 1024) {
    showBanner(
      "Total upload size exceeds 4.2 MB. Serverless Vercel functions limit request payloads to 4.5 MB.",
      true
    );
    return;
  }

  showBanner("");
  renderFileChips(files.map((f) => f.name));
  const formData = new FormData();
  files.forEach((f) => formData.append("files", f));

  try {
    el("browse-btn").disabled = true;
    el("browse-btn").textContent = "Extracting...";
    const data = await apiJson("/api/extract", { method: "POST", body: formData });

    state.docNames = data.doc_names || [];
    state.docText = data.doc_text || "";
    state.sections = data.sections || [];
    state.chunkCount = data.chunk_count || 0;
    state.summary = "";
    state.analyses = {};
    state.chatHistory = [];

    if (data.warnings && data.warnings.length) {
      showBanner(data.warnings.join(" | "), false);
    } else if (!state.docText.trim()) {
      showBanner("No readable text could be extracted from the uploaded file(s).", true);
    }

    renderAnalysisWorkspace();
  } catch (err) {
    showBanner(err.message, true);
  } finally {
    el("browse-btn").disabled = false;
    el("browse-btn").textContent = "Browse files";
  }
}

function downloadTextFile(filename, content, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

async function init() {
  try {
    const cfg = await apiJson("/api/config");
    const select = el("model-select");
    select.innerHTML = cfg.models
      .map((m) => `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`)
      .join("");
    state.model = cfg.default_model || cfg.models[0] || "";
    select.value = state.model;

    if (!cfg.groq_configured) {
      showBanner(
        "GROQ_API_KEY is not configured yet. Document extraction works, and AI calls require GROQ_API_KEY in environment variables.",
        false
      );
    }
  } catch (err) {
    showBanner(`Failed to load configuration: ${err.message}`, true);
  }

  updateHeaderStatus();

  // Sidebar mobile toggle
  el("sidebar-toggle").addEventListener("click", () => {
    el("sidebar").classList.toggle("open");
  });

  // Mode switch
  document.querySelectorAll('input[name="mode"]').forEach((radio) => {
    radio.addEventListener("change", (e) => {
      state.mode = e.target.value;
      el("mode-analysis").classList.toggle("hidden", state.mode !== "analysis");
      el("mode-compare").classList.toggle("hidden", state.mode !== "compare");
      updateHeaderStatus();
    });
  });

  // Model & Top-K & Reader toggle
  el("model-select").addEventListener("change", (e) => {
    state.model = e.target.value;
    updateHeaderStatus();
  });

  el("topk-slider").addEventListener("input", (e) => {
    state.topK = Number(e.target.value);
    el("topk-value").textContent = String(state.topK);
  });

  el("show-full-text").addEventListener("change", (e) => {
    state.showFullText = e.target.checked;
    if (state.docText) renderDocumentReader();
  });

  el("clear-btn").addEventListener("click", () => {
    state.summary = "";
    state.analyses = {};
    state.chatHistory = [];
    state.comparisonResult = "";
    el("compare-result-wrap").classList.add("hidden");
    el("compare-result").innerHTML = "";
    renderAnalysisWorkspace();
  });

  // Tabs
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      el(`tab-${target}`).classList.add("active");
    });
  });

  // Uploader
  const dropzone = el("dropzone");
  const fileInput = el("file-input");

  dropzone.addEventListener("click", (e) => {
    if (e.target.id !== "file-input") fileInput.click();
  });
  el("browse-btn").addEventListener("click", (e) => {
    e.stopPropagation();
    fileInput.click();
  });
  fileInput.addEventListener("change", (e) => handleFilesUpload(e.target.files));

  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    handleFilesUpload(e.dataTransfer.files);
  });

  // Summarize
  el("btn-summarize").addEventListener("click", async () => {
    if (!state.docText) return;
    const btn = el("btn-summarize");
    btn.disabled = true;
    btn.textContent = "Generating...";
    showBanner("");

    try {
      const data = await apiJson("/api/summarize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: state.docText, model: state.model }),
      });
      state.summary = data.summary;
      renderSummary();
      refreshExportPreview();
    } catch (err) {
      showBanner(err.message, true);
    } finally {
      btn.disabled = false;
      btn.textContent = "Generate Summary";
    }
  });

  // Legal Analysis buttons
  document.querySelectorAll(".analyze-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!state.docText) return;
      const aspect = btn.dataset.aspect;
      const origText = btn.textContent;
      btn.disabled = true;
      btn.textContent = "Analyzing...";
      showBanner("");

      try {
        const data = await apiJson("/api/analyze", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: state.docText, aspect, model: state.model }),
        });
        state.analyses[aspect] = data.result;
        renderAnalyses();
        refreshExportPreview();
      } catch (err) {
        showBanner(err.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = origText;
      }
    });
  });

  // Q&A
  el("qa-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = el("qa-input");
    const question = input.value.trim();
    if (!question || !state.docText) return;

    const btn = el("qa-submit");
    btn.disabled = true;
    btn.textContent = "Asking...";
    showBanner("");

    try {
      const data = await apiJson("/api/qa", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: state.docText,
          sections: state.sections,
          question,
          model: state.model,
          chat_history: state.chatHistory.map((t) => ({ role: t.role, content: t.content })),
          top_k: state.topK,
        }),
      });

      state.chatHistory.push({ role: "user", content: question });
      state.chatHistory.push({
        role: "assistant",
        content: data.answer,
        sources: data.sources || [],
      });
      input.value = "";
      renderChat();
      refreshExportPreview();
    } catch (err) {
      showBanner(err.message, true);
    } finally {
      btn.disabled = false;
      btn.textContent = "Ask";
    }
  });

  // Exports
  el("btn-export-md").addEventListener("click", async () => {
    try {
      const data = await apiJson("/api/export/markdown", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          doc_names: state.docNames,
          summary: state.summary,
          analyses: state.analyses,
          chat_history: state.chatHistory,
        }),
      });
      downloadTextFile("legal_report.md", data.markdown, "text/markdown;charset=utf-8");
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  el("btn-export-pdf").addEventListener("click", async () => {
    try {
      const res = await fetch("/api/export/pdf", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          doc_names: state.docNames,
          summary: state.summary,
          analyses: state.analyses,
          chat_history: state.chatHistory,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "PDF export failed.");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "legal_report.pdf";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      showBanner(err.message, true);
    }
  });

  // Compare Contracts
  const fileAInput = el("compare-file-a");
  const fileBInput = el("compare-file-b");
  const updateCompareReady = () => {
    const ready = Boolean(fileAInput.files.length && fileBInput.files.length);
    el("compare-empty").classList.toggle("hidden", ready);
    el("compare-actions").classList.toggle("hidden", !ready);
  };
  fileAInput.addEventListener("change", updateCompareReady);
  fileBInput.addEventListener("change", updateCompareReady);

  el("btn-compare").addEventListener("click", async () => {
    if (!fileAInput.files.length || !fileBInput.files.length) return;
    const btn = el("btn-compare");
    btn.disabled = true;
    btn.textContent = "Comparing...";
    showBanner("");

    const formData = new FormData();
    formData.append("file_a", fileAInput.files[0]);
    formData.append("file_b", fileBInput.files[0]);
    formData.append("model", state.model);

    try {
      const data = await apiJson("/api/compare", { method: "POST", body: formData });
      state.comparisonResult = data.comparison;
      el("compare-result").innerHTML = renderMarkdown(state.comparisonResult);
      el("compare-result-wrap").classList.remove("hidden");
    } catch (err) {
      showBanner(err.message, true);
    } finally {
      btn.disabled = false;
      btn.textContent = "Compare Documents";
    }
  });

  el("btn-download-compare").addEventListener("click", () => {
    if (state.comparisonResult) {
      downloadTextFile("contract_comparison.md", state.comparisonResult, "text/markdown;charset=utf-8");
    }
  });
}

document.addEventListener("DOMContentLoaded", init);
