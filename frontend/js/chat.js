import { apiFetch, streamChat } from "./api.js";
import { escapeHtml, initShell, showToast } from "./app.js";

const messagesEl = document.getElementById("chatMessages");
const inspectorEl = document.getElementById("inspectorBody");
const sourceCountEl = document.getElementById("sourceCount");
const docFilterEl = document.getElementById("docFilter");
const deptFilterEl = document.getElementById("deptFilter");
const formEl = document.getElementById("chatForm");
const inputEl = document.getElementById("questionInput");
const sendBtn = document.getElementById("sendBtn");

async function initChat() {
  const user = await initShell("chat", "AI Chat Assistant");
  if (!user) return;
  await loadAuthorizedDocFilters();
}

async function loadAuthorizedDocFilters() {
  try {
    const docs = await apiFetch("/documents");
    const uniqueDepts = [...new Set(docs.map((d) => d.department))];
    docs.forEach((doc) => {
      const opt = document.createElement("option");
      opt.value = doc.doc_name;
      opt.textContent = doc.doc_name;
      docFilterEl.appendChild(opt);
    });
    uniqueDepts.forEach((dept) => {
      const opt = document.createElement("option");
      opt.value = dept;
      opt.textContent = dept;
      deptFilterEl.appendChild(opt);
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

function appendMessage(role, text, meta = "") {
  const empty = messagesEl.querySelector(".empty-state");
  if (empty) empty.remove();

  const div = document.createElement("div");
  div.className = `msg msg-${role}`;
  div.innerHTML = `<div class="msg-body">${escapeHtml(text)}</div>${meta ? `<div class="msg-meta">${escapeHtml(meta)}</div>` : ""}`;
  messagesEl.appendChild(div);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return div;
}

function renderSources(sources) {
  sourceCountEl.textContent = `${sources.length} sources`;
  if (!sources.length) {
    inspectorEl.innerHTML = `<div class="empty-state">No authorized context chunks matched this query.</div>`;
    return;
  }

  inspectorEl.innerHTML = sources
    .map(
      (src, idx) => `
      <div class="source-card">
        <div class="source-card-top">
          <span class="source-doc">[${idx + 1}] ${escapeHtml(src.doc_name)}</span>
          <span class="badge badge-${escapeHtml(src.access_level)}">${escapeHtml(src.access_level)}</span>
        </div>
        <div class="source-meta">Page ${src.page_num} &bull; ${escapeHtml(src.department)} &bull; Score ${src.score}</div>
        <div class="source-excerpt">${escapeHtml(src.excerpt)}</div>
      </div>
    `
    )
    .join("");
}

formEl.addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = inputEl.value.trim();
  if (!question) return;

  inputEl.value = "";
  sendBtn.disabled = true;
  appendMessage("user", question);

  const assistantDiv = appendMessage("assistant", "Retrieving authorized BFSI documents...");
  const bodyEl = assistantDiv.querySelector(".msg-body");
  let accumulated = "";
  const startedAt = performance.now();

  const payload = {
    question,
    top_k: 5,
    doc_name: docFilterEl.value || null,
    department: deptFilterEl.value || null,
  };

  try {
    await streamChat(payload, {
      onSources: (sources) => {
        renderSources(sources);
        bodyEl.textContent = "";
      },
      onToken: (token) => {
        accumulated += token;
        bodyEl.textContent = accumulated;
        messagesEl.scrollTop = messagesEl.scrollHeight;
      },
      onError: (errMsg) => {
        bodyEl.textContent = `Error: ${errMsg}`;
        showToast(errMsg, "error");
      },
      onDone: () => {
        const ms = Math.round(performance.now() - startedAt);
        const meta = document.createElement("div");
        meta.className = "msg-meta";
        meta.textContent = `Completed in ${ms} ms`;
        assistantDiv.appendChild(meta);
      },
    });
  } catch (err) {
    bodyEl.textContent = `Request failed: ${err.message}`;
    showToast(err.message, "error");
  } finally {
    sendBtn.disabled = false;
    inputEl.focus();
  }
});

document.getElementById("clearChatBtn").addEventListener("click", () => {
  messagesEl.innerHTML = `<div class="empty-state">Ask a regulatory, policy, or compliance question against your authorized BFSI documents.</div>`;
  inspectorEl.innerHTML = `<div class="empty-state">Retrieved source citations and page excerpts will appear here.</div>`;
  sourceCountEl.textContent = "0 sources";
});

initChat();