import { useEffect, useState } from "react";
import { api } from "../api";

const SAMPLE_ISSUES = [
  { label: "Driver did not arrive", text: "My driver never showed up and I waited 15 minutes at the pickup spot." },
  { label: "Charged twice", text: "I was charged twice for the same ride, please refund the extra charge." },
  { label: "Lost item", text: "I left my phone in the car after my trip, can you help me get it back?" },
  { label: "Wrong pickup location", text: "The driver picked me up from the wrong spot and I had to walk 10 minutes to find them." },
  { label: "Unsafe driving", text: "My driver was speeding and ran a red light, I felt very unsafe the whole ride." },
  { label: "Missing Eats item", text: "My Uber Eats order arrived but the chips and churros were missing." },
];

export default function ComplaintForm({ onResult }) {
  const [trips, setTrips] = useState([]);
  const [orders, setOrders] = useState([]);
  const [userId, setUserId] = useState("");
  const [tripId, setTripId] = useState("");
  const [orderId, setOrderId] = useState("");
  const [complaintText, setComplaintText] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  useEffect(() => {
    api.listTrips().then(setTrips).catch(() => {});
    api.listOrders().then(setOrders).catch(() => {});
  }, []);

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

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    setResult(null);
    setLoading(true);
    try {
      const payload = {
        user_id: userId,
        trip_id: tripId || null,
        order_id: orderId || null,
        complaint_text: complaintText,
      };
      const res = await api.submitComplaint(payload);
      setResult(res);
      onResult?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="card">
      <h2 style={{ marginTop: 0 }}>File a complaint</h2>
      <p className="muted">
        Pick a sample trip/order to auto-fill the IDs, choose (or write) a
        complaint, and submit — the agent will classify it, pull the
        trip/order and payment data, search support policy, and respond.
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

      <form onSubmit={handleSubmit}>
        <label>User ID</label>
        <input value={userId} onChange={(e) => setUserId(e.target.value)} required />

        <label>Trip ID (optional)</label>
        <input value={tripId} onChange={(e) => setTripId(e.target.value)} placeholder="trip_..." />

        <label>Order ID (optional)</label>
        <input value={orderId} onChange={(e) => setOrderId(e.target.value)} placeholder="order_..." />

        <label>Complaint</label>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 8 }}>
          {SAMPLE_ISSUES.map((s) => (
            <button
              key={s.label}
              type="button"
              onClick={() => setComplaintText(s.text)}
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
          value={complaintText}
          onChange={(e) => setComplaintText(e.target.value)}
          placeholder="Describe the issue..."
          required
        />

        <button className="primary" type="submit" disabled={loading}>
          {loading ? "Processing..." : "Submit complaint"}
        </button>
      </form>

      {error && <div className="error-box">{error}</div>}

      {result && (
        <div className="response-box">
          <div className="ticket-meta">
            <span className={`badge ${result.escalated ? "escalated" : "resolved"}`}>
              {result.escalated ? "escalated" : result.status}
            </span>
            <span>category: {result.category}</span>
            {result.refund_amount_usd != null && result.refund_amount_usd > 0 && (
              <span>refund: ${result.refund_amount_usd.toFixed(2)}</span>
            )}
            <span className="muted">ticket {result.ticket_id}</span>
          </div>
          <div>{result.response_text}</div>
        </div>
      )}
    </div>
  );
}
