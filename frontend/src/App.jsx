import { useState } from "react";
import ChatPanel from "./components/ChatPanel.jsx";
import TicketList from "./components/TicketList.jsx";

export default function App() {
  const [tab, setTab] = useState("chat");
  const [refreshKey, setRefreshKey] = useState(0);

  return (
    <div className="app-shell">
      <div className="app-header">
        <div className="app-header-text">
          <h1>Uber AI Customer-Support Agent</h1>
          <span className="app-subtitle">Classify · retrieve · search policy · confirm · respond · escalate</span>
        </div>
        <span className="live-dot">Agent online</span>
      </div>

      <div className="tabs">
        <button
          className={`tab-button ${tab === "chat" ? "active" : ""}`}
          onClick={() => setTab("chat")}
        >
          Chat with agent
        </button>
        <button
          className={`tab-button ${tab === "tickets" ? "active" : ""}`}
          onClick={() => setTab("tickets")}
        >
          Support tickets
        </button>
      </div>

      {tab === "chat" && <ChatPanel onResolved={() => setRefreshKey((k) => k + 1)} />}
      {tab === "tickets" && <TicketList refreshKey={refreshKey} />}
    </div>
  );
}
