import { apiFetch } from "./api.js";
import { escapeHtml, formatDate, initShell, showToast } from "./app.js";

const tbody = document.getElementById("docsTableBody");
const searchInput = document.getElementById("searchInput");
const levelFilter = document.getElementById("levelFilter");
const countBadge = document.getElementById("docCountBadge");

let currentUser = null;
let allDocs = [];

function renderDocs() {
  const query = searchInput.value.trim().toLowerCase();
  const level = levelFilter.value;

  const filtered = allDocs.filter((doc) => {
    const matchText =
      !query ||
      doc.doc_name.toLowerCase().includes(query) ||
      doc.department.toLowerCase().includes(query) ||
      doc.doc_type.toLowerCase().includes(query);
    const matchLevel = !level || doc.access_level === level;
    return matchText && matchLevel;
  });

  countBadge.textContent = `${filtered.length} document${filtered.length === 1 ? "" : "s"}`;
  const isAdmin = currentUser?.role === "admin";

  if (!filtered.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="empty-state">No authorized documents match your filter.</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered
    .map(
      (doc) => `
      <tr>
        <td><strong>${escapeHtml(doc.doc_name)}</strong></td>
        <td>${escapeHtml(doc.doc_type)}</td>
        <td>${escapeHtml(doc.department)}</td>
        <td><span class="badge badge-${escapeHtml(doc.access_level)}">${escapeHtml(doc.access_level)}</span></td>
        <td>${doc.page_count}p / ${doc.chunk_count}c</td>
        <td>${escapeHtml(doc.uploaded_by)}</td>
        <td>${formatDate(doc.created_at)}</td>
        <td>
          ${
            isAdmin
              ? `<div class="action-group">
                  <select class="select acl-select" data-id="${doc.id}" style="padding: 5px 8px; width: 120px;">
                    ${["public", "internal", "restricted", "confidential"]
                      .map((lvl) => `<option value="${lvl}"${lvl === doc.access_level ? " selected" : ""}>${lvl}</option>`)
                      .join("")}
                  </select>
                  <button class="btn btn-danger delete-btn" data-id="${doc.id}" data-name="${escapeHtml(doc.doc_name)}" type="button">Delete</button>
                </div>`
              : `<span class="badge badge-neutral">Read Only</span>`
          }
        </td>
      </tr>
    `
    )
    .join("");

  if (isAdmin) {
    tbody.querySelectorAll(".acl-select").forEach((sel) => {
      sel.addEventListener("change", async () => {
        try {
          await apiFetch(`/documents/${sel.dataset.id}/acl`, {
            method: "PATCH",
            body: JSON.stringify({ access_level: sel.value }),
          });
          showToast("Access classification updated.", "success");
          await loadDocuments();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });

    tbody.querySelectorAll(".delete-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm(`Delete "${btn.dataset.name}" from Qdrant and SQL storage?`)) return;
        try {
          await apiFetch(`/documents/${btn.dataset.id}`, { method: "DELETE" });
          showToast(`Deleted ${btn.dataset.name}.`, "success");
          await loadDocuments();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  }
}

async function loadDocuments() {
  try {
    allDocs = await apiFetch("/documents");
    renderDocs();
  } catch (err) {
    showToast(err.message, "error");
  }
}

searchInput.addEventListener("input", renderDocs);
levelFilter.addEventListener("change", renderDocs);
document.getElementById("refreshDocsBtn").addEventListener("click", loadDocuments);

async function init() {
  currentUser = await initShell("inventory", "Document Inventory");
  if (!currentUser) return;
  await loadDocuments();
}

init();