import { useEffect, useRef, useState } from "react";
import { api } from "../api";

const SAMPLE_ISSUES = [
  { label: "Driver did not arrive", text: "My driver never showed up and I waited 15 minutes at the pickup spot." },
  { label: "Charged twice", text: "I was charged twice for the same ride, please refund the extra charge." },
  { label: "Lost item", text: "I left my phone in the car after my trip, can you help me get it back?" },
  { label: "Wrong pickup location", text: "The driver picked me up from the wrong spot and I had to walk 10 minutes to find them." },
  { label: "Unsafe driving", text: "My driver was speeding and ran a red light, I felt very unsafe the whole ride." },
  { label: "Missing Eats item", text: "My Uber Eats order arrived but the chips and churros were missing." },
];

function Bubble({ role, children }) {
  const isAgent = role === "agent";
  return (
    <div style={{ display: "flex", justifyContent: isAgent ? "flex-start" : "flex-end", marginBottom: 10 }}>
      <div
        style={{
          maxWidth: "78%",
          padding: "10px 14px",
          borderRadius: 14,
          fontSize: 14,
          lineHeight: 1.45,
          background: isAgent ? "#f0f4ff" : "#000",
          color: isAgent ? "#1a1a1a" : "white",
          borderTopLeftRadius: isAgent ? 4 : 14,
          borderTopRightRadius: isAgent ? 14 : 4,
          whiteSpace: "pre-wrap",
        }}
      >
        {children}
      </div>
    </div>
  );
}

export default function ChatPanel({ onResolved }) {
  const [trips, setTrips] = useState([]);
  const [orders, setOrders] = useState([]);
  const [userId, setUserId] = useState("");
  const [tripId, setTripId] = useState("");
  const [orderId, setOrderId] = useState("");
  const [firstMessage, setFirstMessage] = useState("");

  const [sessionId, setSessionId] = useState(null);
  const [messages, setMessages] = useState([]); // [{role, content}]
  const [awaitingUser, setAwaitingUser] = useState(false);
  const [completed, setCompleted] = useState(false);
  const [summary, setSummary] = useState(null);
  const [replyText, setReplyText] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const scrollRef = useRef(null);

  useEffect(() => {
    api.listTrips().then(setTrips).catch(() => {});
    api.listOrders().then(setOrders).catch(() => {});
  }, []);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  function applySampleTrip(trip) {
    setTripId(trip.id);
    setOrderId("");
    setUserId(trip.rider_id);
  }

  function applySampleOrder(order) {
    setOrderId(order.id);
    setTripId("");
    setUserId(order.customer_id);
  }

  function resetConversation() {
    setSessionId(null);
    setMessages([]);
    setAwaitingUser(false);
    setCompleted(false);
    setSummary(null);
    setReplyText("");
    setError(null);
    setFirstMessage("");
  }

  async function handleStart(e) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await api.startChat({
        user_id: userId,
        trip_id: tripId || null,
        order_id: orderId || null,
        message: firstMessage,
      });
      setSessionId(res.session_id);
      setMessages([
        { role: "user", content: firstMessage },
        { role: "agent", content: res.agent_message },
      ]);
      setAwaitingUser(res.awaiting_user);
      setCompleted(res.completed);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleReply(e) {
    e.preventDefault();
    if (!replyText.trim()) return;
    setError(null);
    setLoading(true);
    const userText = replyText;
    setMessages((m) => [...m, { role: "user", content: userText }]);
    setReplyText("");
    try {
      const res = await api.replyChat(sessionId, userText);
      setMessages((m) => [...m, { role: "agent", content: res.agent_message }]);
      setAwaitingUser(!res.completed);
      setCompleted(res.completed);
      if (res.completed) {
        setSummary(res);
        onResolved?.();
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  if (!sessionId) {
    return (
      <div className="card">
        <h2 style={{ marginTop: 0 }}>Chat with the support agent</h2>
        <p className="muted">
          Pick a sample trip/order, describe what happened, and start the conversation. The
          agent will look up the case and ask you a confirming question before it resolves
          anything — this isn't a one-shot form, it's an actual back-and-forth.
        </p>

        <label>Quick-fill from a sample trip</label>
        <select
          value={tripId}
          onChange={(e) => {
            const t = trips.find((t) => t.id === e.target.value);
            if (t) applySampleTrip(t);
          }}
        >
          <option value="">-- select a sample trip --</option>
          {trips.map((t) => (
            <option key={t.id} value={t.id}>
              {t.id} — {t.rider_name} ({t.status})
            </option>
          ))}
        </select>

        <label>...or a sample Eats order</label>
        <select
          value={orderId}
          onChange={(e) => {
            const o = orders.find((o) => o.id === e.target.value);
            if (o) applySampleOrder(o);
          }}
        >
          <option value="">-- select a sample order --</option>
          {orders.map((o) => (
            <option key={o.id} value={o.id}>
              {o.id} — {o.customer_name} ({o.restaurant_name})
            </option>
          ))}
        </select>

        <form onSubmit={handleStart}>
          <label>User ID</label>
          <input value={userId} onChange={(e) => setUserId(e.target.value)} required />

          <label>Trip ID (optional)</label>
          <input value={tripId} onChange={(e) => setTripId(e.target.value)} placeholder="trip_..." />

          <label>Order ID (optional)</label>
          <input value={orderId} onChange={(e) => setOrderId(e.target.value)} placeholder="order_..." />

          <label>What happened?</label>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 8 }}>
            {SAMPLE_ISSUES.map((s) => (
              <button
                key={s.label}
                type="button"
                onClick={() => setFirstMessage(s.text)}
                style={{
                  fontSize: 12,
                  padding: "4px 10px",
                  borderRadius: 999,
                  border: "1px solid #ddd",
                  background: "#fafafa",
                  cursor: "pointer",
                }}
              >
                {s.label}
              </button>
            ))}
          </div>
          <textarea
            value={firstMessage}
            onChange={(e) => setFirstMessage(e.target.value)}
            placeholder="Describe the issue..."
            required
          />

          <button className="primary" type="submit" disabled={loading}>
            {loading ? "Starting..." : "Start conversation"}
          </button>
        </form>

        {error && <div className="error-box">{error}</div>}
      </div>
    );
  }

  return (
    <div className="card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
        <h2 style={{ margin: 0 }}>Chat with the support agent</h2>
        <button
          type="button"
          onClick={resetConversation}
          style={{ fontSize: 12, padding: "5px 12px", borderRadius: 999, border: "1px solid #ddd", background: "white", cursor: "pointer" }}
        >
          New conversation
        </button>
      </div>

      <div ref={scrollRef} style={{ maxHeight: 420, overflowY: "auto", padding: "4px 4px 8px" }}>
        {messages.map((m, i) => (
          <Bubble key={i} role={m.role}>
            {m.content}
          </Bubble>
        ))}
      </div>

      {completed && summary && (
        <div className="response-box">
          <div className="ticket-meta">
            <span className={`badge ${summary.escalated ? "escalated" : summary.status}`}>
              {summary.escalated ? "escalated" : summary.status}
            </span>
            <span>category: {summary.category}</span>
            {summary.refund_amount_usd != null && summary.refund_amount_usd > 0 && (
              <span>refund: ${summary.refund_amount_usd.toFixed(2)}</span>
            )}
            <span className="muted">ticket {summary.ticket_id}</span>
          </div>
          <div className="muted">Conversation resolved. Start a new one for another issue.</div>
        </div>
      )}

      {!completed && (
        <form onSubmit={handleReply} style={{ display: "flex", gap: 8, marginTop: 8 }}>
          <input
            style={{ flex: 1 }}
            value={replyText}
            onChange={(e) => setReplyText(e.target.value)}
            placeholder={awaitingUser ? "Type your reply..." : "..."}
            disabled={loading}
          />
          <button className="primary" style={{ marginTop: 0 }} type="submit" disabled={loading || !replyText.trim()}>
            {loading ? "..." : "Send"}
          </button>
        </form>
      )}

      {error && <div className="error-box">{error}</div>}
    </div>
  );
}
