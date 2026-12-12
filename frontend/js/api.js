const API_BASE = "/api/v1";

export function getToken() {
  return localStorage.getItem("findocmind_token");
}

export function setSession(token, user) {
  localStorage.setItem("findocmind_token", token);
  localStorage.setItem("findocmind_user", JSON.stringify(user));
}

export function getStoredUser() {
  const raw = localStorage.getItem("findocmind_user");
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

export function clearSession() {
  localStorage.removeItem("findocmind_token");
  localStorage.removeItem("findocmind_user");
}

export async function apiFetch(path, options = {}) {
  const token = getToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE}${path}`, { ...options, headers });

  if (response.status === 401) {
    clearSession();
    if (!window.location.pathname.endsWith("/login.html")) {
      window.location.href = "/pages/login.html";
    }
    throw new Error("Session expired. Please sign in again.");
  }

  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json")
    ? await response.json()
    : await response.text();

  if (!response.ok) {
    const detail = typeof data === "object" && data?.detail ? data.detail : "Request failed.";
    throw new Error(detail);
  }
  return data;
}

export async function streamChat(payload, { onSources, onToken, onDone, onError }) {
  const token = getToken();
  const response = await fetch(`${API_BASE}/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `Stream error (${response.status})`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const events = buffer.split("\n\n");
    buffer = events.pop() || "";

    for (const rawEvent of events) {
      let eventName = "message";
      let dataStr = "";
      for (const line of rawEvent.split("\n")) {
        if (line.startsWith("event:")) eventName = line.slice(6).trim();
        if (line.startsWith("data:")) dataStr += line.slice(5).trim();
      }
      if (!dataStr) continue;
      const parsed = JSON.parse(dataStr);
      if (eventName === "sources" && onSources) onSources(parsed);
      else if (eventName === "token" && onToken) onToken(parsed.token || "");
      else if (eventName === "error" && onError) onError(parsed.error || "Stream failed.");
      else if (eventName === "done" && onDone) onDone();
    }
  }
}