import { apiFetch } from "./api.js";
import { escapeHtml, formatDate, initShell, showToast } from "./app.js";

const usersBody = document.getElementById("usersTableBody");
const securityBody = document.getElementById("securityTableBody");
const auditBody = document.getElementById("auditTableBody");
const securityCount = document.getElementById("securityCount");

function renderLogRows(target, logs, emptyMsg) {
  if (!logs.length) {
    target.innerHTML = `<tr><td colspan="6" class="empty-state">${emptyMsg}</td></tr>`;
    return;
  }
  target.innerHTML = logs
    .map(
      (log) => `
      <tr>
        <td>${formatDate(log.created_at)}</td>
        <td>${escapeHtml(log.user_email)}</td>
        <td>${escapeHtml(log.user_role)}</td>
        <td><code>${escapeHtml(log.action)}</code></td>
        <td><span class="badge badge-${escapeHtml(log.status)}">${escapeHtml(log.status)}</span></td>
        <td>${escapeHtml(log.details || "-")}</td>
      </tr>
    `
    )
    .join("");
}

async function loadAuditData() {
  try {
    const [logs, alerts] = await Promise.all([
      apiFetch("/governance/audit-logs?limit=100"),
      apiFetch("/governance/security-events?limit=50"),
    ]);
    securityCount.textContent = `${alerts.length} alert${alerts.length === 1 ? "" : "s"}`;
    renderLogRows(securityBody, alerts, "No blocked queries, failed logins, or denied actions.");
    renderLogRows(auditBody, logs, "No audit events logged yet.");
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function loadUsers() {
  try {
    const users = await apiFetch("/auth/users");
    usersBody.innerHTML = users
      .map(
        (u) => `
        <tr>
          <td><strong>${escapeHtml(u.full_name)}</strong></td>
          <td>${escapeHtml(u.email)}</td>
          <td>
            <select class="select role-select" data-id="${u.id}" data-active="${u.is_active}" style="width: 180px; padding: 5px 8px;">
              ${["customer_support", "underwriter_analyst", "compliance_auditor", "admin"]
                .map((r) => `<option value="${r}"${r === u.role ? " selected" : ""}>${r}</option>`)
                .join("")}
            </select>
          </td>
          <td><span class="badge ${u.is_active ? "badge-success" : "badge-failed"}">${u.is_active ? "Active" : "Disabled"}</span></td>
          <td>${formatDate(u.created_at)}</td>
        </tr>
      `
      )
      .join("");

    usersBody.querySelectorAll(".role-select").forEach((sel) => {
      sel.addEventListener("change", async () => {
        try {
          await apiFetch(`/auth/users/${sel.dataset.id}`, {
            method: "PATCH",
            body: JSON.stringify({ role: sel.value, is_active: sel.dataset.active === "true" }),
          });
          showToast("User role updated.", "success");
          await loadAuditData();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

document.getElementById("createUserForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/auth/users", {
      method: "POST",
      body: JSON.stringify({
        email: document.getElementById("newEmail").value.trim(),
        full_name: document.getElementById("newName").value.trim(),
        password: document.getElementById("newPass").value,
        role: document.getElementById("newRole").value,
      }),
    });
    showToast("User created.", "success");
    e.target.reset();
    await Promise.all([loadUsers(), loadAuditData()]);
  } catch (err) {
    showToast(err.message, "error");
  }
});

document.getElementById("refreshAuditBtn").addEventListener("click", loadAuditData);

async function init() {
  const user = await initShell("governance", "Governance & Audit");
  if (!user) return;
  if (user.role === "admin") {
    document.getElementById("adminUserSection").style.display = "block";
    await loadUsers();
  }
  await loadAuditData();
}

init();