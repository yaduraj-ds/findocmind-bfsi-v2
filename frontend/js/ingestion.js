import { apiFetch } from "./api.js";
import { escapeHtml, formatDate, initShell, showToast } from "./app.js";

const form = document.getElementById("uploadForm");
const fileInput = document.getElementById("pdfFile");
const dropzone = document.getElementById("dropzone");
const syncBtn = document.getElementById("syncBtn");
const asyncBtn = document.getElementById("asyncBtn");
const alertBox = document.getElementById("uploadAlert");
const jobsBody = document.getElementById("jobsTableBody");

function showAlert(message, type) {
  alertBox.className = `alert alert-${type}`;
  alertBox.textContent = message;
  alertBox.style.display = "block";
}

function buildFormData() {
  const file = fileInput.files[0];
  if (!file) throw new Error("Please select a PDF file first.");
  const fd = new FormData();
  fd.append("file", file);
  fd.append("access_level", document.getElementById("accessLevel").value);
  fd.append("department", document.getElementById("department").value.trim() || "compliance");
  fd.append("doc_type", document.getElementById("docType").value);
  fd.append("chunk_size", document.getElementById("chunkSize").value);
  fd.append("chunk_overlap", document.getElementById("chunkOverlap").value);
  return fd;
}

async function submitUpload(mode) {
  alertBox.style.display = "none";
  let fd;
  try {
    fd = buildFormData();
  } catch (err) {
    showAlert(err.message, "error");
    return;
  }

  syncBtn.disabled = true;
  asyncBtn.disabled = true;
  const endpoint = mode === "async" ? "/ingestion/upload-async" : "/documents/upload";

  try {
    const result = await apiFetch(endpoint, { method: "POST", body: fd });
    if (mode === "async") {
      showAlert(`Job ${result.job_id.slice(0, 8)} queued for ${result.doc_name} (status: ${result.status}).`, "info");
      showToast("Async ingestion job queued.", "success");
      await loadJobs();
    } else {
      showAlert(
        `Indexed "${result.doc_name}" (${result.page_count} pages, ${result.chunk_count} chunks, ${result.total_tokens} tokens).`,
        "success"
      );
      showToast("Document indexed successfully.", "success");
    }
    form.reset();
  } catch (err) {
    showAlert(err.message, "error");
    showToast(err.message, "error");
  } finally {
    syncBtn.disabled = false;
    asyncBtn.disabled = false;
  }
}

async function loadJobs() {
  try {
    const jobs = await apiFetch("/ingestion/jobs");
    if (!jobs.length) {
      jobsBody.innerHTML = `<tr><td colspan="7" class="empty-state">No background ingestion jobs recorded yet.</td></tr>`;
      return;
    }
    jobsBody.innerHTML = jobs
      .map(
        (job) => `
        <tr>
          <td><code>${escapeHtml(job.job_id.slice(0, 8))}</code></td>
          <td><strong>${escapeHtml(job.doc_name)}</strong></td>
          <td><span class="badge badge-${escapeHtml(job.access_level)}">${escapeHtml(job.access_level)}</span></td>
          <td><span class="badge badge-${escapeHtml(job.status)}">${escapeHtml(job.status)}</span></td>
          <td>${job.chunk_count}</td>
          <td>${formatDate(job.updated_at)}</td>
          <td style="color: var(--danger); max-width: 240px;">${escapeHtml(job.error_message || "-")}</td>
        </tr>
      `
      )
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

dropzone.addEventListener("dragover", (e) => {
  e.preventDefault();
  dropzone.classList.add("dragover");
});

dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));

dropzone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropzone.classList.remove("dragover");
  if (e.dataTransfer.files.length) {
    fileInput.files = e.dataTransfer.files;
  }
});

form.addEventListener("submit", (e) => {
  e.preventDefault();
  submitUpload("sync");
});

asyncBtn.addEventListener("click", () => submitUpload("async"));
document.getElementById("refreshJobsBtn").addEventListener("click", loadJobs);

async function init() {
  const user = await initShell("ingestion", "Document Ingestion");
  if (!user) return;
  if (user.role !== "admin") {
    showAlert("Only Admin accounts can ingest documents.", "error");
    syncBtn.disabled = true;
    asyncBtn.disabled = true;
  }
  await loadJobs();
}

init();