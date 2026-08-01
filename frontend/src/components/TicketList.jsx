import { useEffect, useMemo, useState } from "react";
import { api } from "../api";

const STATUS_FILTERS = ["all", "open", "resolved", "escalated"];

export default function TicketList({ refreshKey }) {
  const [tickets, setTickets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [statusFilter, setStatusFilter] = useState("all");
  const [categoryFilter, setCategoryFilter] = useState("all");

  useEffect(() => {
    setLoading(true);
    api
      .listTickets()
      .then(setTickets)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [refreshKey]);

  const stats = useMemo(() => {
    const escalated = tickets.filter((t) => t.escalated).length;
    const open = tickets.filter((t) => !t.escalated && t.status === "open").length;
    const totalRefunded = tickets.reduce((sum, t) => sum + (t.refund_amount_usd || 0), 0);
    return { total: tickets.length, escalated, open, totalRefunded };
  }, [tickets]);

  const categories = useMemo(
    () => ["all", ...Array.from(new Set(tickets.map((t) => t.category)))],
    [tickets]
  );

  const filteredTickets = useMemo(() => {
    return tickets.filter((t) => {
      const statusMatches =
        statusFilter === "all" ||
        (statusFilter === "escalated" ? t.escalated : !t.escalated && t.status === statusFilter);
      const categoryMatches = categoryFilter === "all" || t.category === categoryFilter;
      return statusMatches && categoryMatches;
    });
  }, [tickets, statusFilter, categoryFilter]);

  if (loading) return <div className="card muted">Loading tickets...</div>;
  if (error) return <div className="card error-box">{error}</div>;
  if (tickets.length === 0) return <div className="card muted">No tickets yet — file a complaint to create one.</div>;

  return (
    <>
      <div className="stat-grid">
        <div className="stat-card">
          <div className="stat-value">{stats.total}</div>
          <div className="stat-label">Total tickets</div>
        </div>
        <div className="stat-card">
          <div className="stat-value">{stats.open}</div>
          <div className="stat-label">Open</div>
        </div>
        <div className="stat-card stat-card--alert">
          <div className="stat-value">{stats.escalated}</div>
          <div className="stat-label">Escalated to human</div>
        </div>
        <div className="stat-card">
          <div className="stat-value">${stats.totalRefunded.toFixed(2)}</div>
          <div className="stat-label">Total refunded</div>
        </div>
      </div>

      <div className="card">
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 12 }}>
          <h2 style={{ margin: 0 }}>Support tickets ({filteredTickets.length})</h2>
        </div>

        <div className="filter-row">
          <span className="filter-label">Status:</span>
          {STATUS_FILTERS.map((s) => (
            <button
              key={s}
              className={`filter-chip ${statusFilter === s ? "active" : ""}`}
              onClick={() => setStatusFilter(s)}
            >
              {s}
            </button>
          ))}
        </div>

        <div className="filter-row">
          <span className="filter-label">Category:</span>
          {categories.map((c) => (
            <button
              key={c}
              className={`filter-chip ${categoryFilter === c ? "active" : ""}`}
              onClick={() => setCategoryFilter(c)}
            >
              {c.replace(/_/g, " ")}
            </button>
          ))}
        </div>

        {filteredTickets.length === 0 && (
          <div className="muted" style={{ padding: "16px 0" }}>
            No tickets match these filters.
          </div>
        )}

        {filteredTickets.map((t) => (
          <div className="ticket-row" key={t.id}>
            <div className="ticket-meta">
              <span className={`badge ${t.escalated ? "escalated" : t.status}`}>
                {t.escalated ? "escalated" : t.status}
              </span>
              <span>{t.category.replace(/_/g, " ")}</span>
              {t.refund_amount_usd != null && t.refund_amount_usd > 0 && (
                <span>refund ${t.refund_amount_usd.toFixed(2)}</span>
              )}
              <span className="muted">{new Date(t.created_at).toLocaleString()}</span>
            </div>
            <div style={{ fontSize: 14, marginBottom: 4 }}>
              <strong>Complaint:</strong> {t.complaint_text}
            </div>
            {t.response_text && (
              <div style={{ fontSize: 14, color: "#444" }}>
                <strong>Response:</strong> {t.response_text}
              </div>
            )}
          </div>
        ))}
      </div>
    </>
  );
}
