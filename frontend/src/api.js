const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed: ${res.status}`);
  }
  return res.json();
}

export const api = {
  submitComplaint: (payload) =>
    request("/api/complaints", { method: "POST", body: JSON.stringify(payload) }),
  listTickets: () => request("/api/tickets"),
  listTrips: () => request("/api/trips"),
  listOrders: () => request("/api/orders"),
  startChat: (payload) =>
    request("/api/chat/start", { method: "POST", body: JSON.stringify(payload) }),
  replyChat: (sessionId, message) =>
    request(`/api/chat/${sessionId}/reply`, { method: "POST", body: JSON.stringify({ message }) }),
  getChat: (sessionId) => request(`/api/chat/${sessionId}`),
};
