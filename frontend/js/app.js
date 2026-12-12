import { ROLE_NAV_PERMISSIONS, logoutUser, requireAuth } from "./auth.js";

const NAV_ITEMS = [
  { key: "dashboard", label: "Dashboard", href: "/pages/dashboard.html" },
  { key: "chat", label: "AI Chat Assistant", href: "/pages/chat.html" },
  { key: "ingestion", label: "Document Ingestion", href: "/pages/ingestion.html" },
  { key: "inventory", label: "Document Inventory", href: "/pages/inventory.html" },
  { key: "evaluation", label: "RAGAS Evaluation", href: "/pages/evaluation.html" },
  { key: "governance", label: "Governance & Audit", href: "/pages/governance.html" },
];

export async function initShell(activeKey, pageTitle) {
  const user = await requireAuth();
  if (!user) return null;

  const sidebar = document.getElementById("sidebar");
  if (sidebar) {
    const linksHtml = NAV_ITEMS.map((item) => {
      const allowed = ROLE_NAV_PERMISSIONS[item.key]?.includes(user.role);
      const cls = `nav-item${item.key === activeKey ? " active" : ""}${allowed ? "" : " hidden"}`;
      return `<a class="${cls}" href="${item.href}">${item.label}</a>`;
    }).join("");

    sidebar.innerHTML = `
      <div class="sidebar-brand">
        <h1>FinDocMind</h1>
        <span>Enterprise BFSI RAG</span>
      </div>
      <nav class="sidebar-nav">${linksHtml}</nav>
      <div class="sidebar-footer">
        <div class="user-meta">
          <strong>${escapeHtml(user.full_name)}</strong>
          <small>${escapeHtml(user.role.replace("_", " "))}</small>
        </div>
        <button id="logoutBtn" class="btn btn-ghost-dark" type="button">Sign Out</button>
      </div>
    `;
    document.getElementById("logoutBtn")?.addEventListener("click", logoutUser);
  }

  const titleEl = document.getElementById("pageTitle");
  if (titleEl) titleEl.textContent = pageTitle;

  const topbarUser = document.getElementById("topbarUser");
  if (topbarUser) topbarUser.textContent = user.email;

  return user;
}

export function showToast(message, type = "info") {
  const existing = document.querySelector(".toast");
  if (existing) existing.remove();
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

export function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function formatDate(iso) {
  if (!iso) return "-";
  return new Date(iso).toLocaleString();
}