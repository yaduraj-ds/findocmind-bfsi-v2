import { apiFetch, clearSession, getStoredUser, getToken, setSession } from "./api.js";

export const ROLE_NAV_PERMISSIONS = {
  dashboard: ["customer_support", "underwriter_analyst", "compliance_auditor", "admin"],
  chat: ["customer_support", "underwriter_analyst", "compliance_auditor", "admin"],
  inventory: ["customer_support", "underwriter_analyst", "compliance_auditor", "admin"],
  ingestion: ["admin"],
  evaluation: ["underwriter_analyst", "compliance_auditor", "admin"],
  governance: ["compliance_auditor", "admin"],
};

export async function loginUser(email, password) {
  const data = await apiFetch("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  setSession(data.access_token, data.user);
  return data.user;
}

export function logoutUser() {
  clearSession();
  window.location.href = "/pages/login.html";
}

export async function requireAuth() {
  if (!getToken()) {
    window.location.href = "/pages/login.html";
    return null;
  }
  const cached = getStoredUser();
  if (cached) return cached;
  const user = await apiFetch("/auth/me");
  localStorage.setItem("findocmind_user", JSON.stringify(user));
  return user;
}