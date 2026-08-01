# Uber AI Customer-Support Agent

An agentic customer-support system for Uber-style complaints (driver no-show,
duplicate charges, lost items, wrong pickup, unsafe driving, refund requests,
missing Eats items), inspired by the intent behind Uber's real-world **COTA**
system (NLP classification + recommended resolutions for support tickets).

```
User complaint
     |
Classify the issue            (LLM, structured output)
     |
Retrieve trip or order info   (get_trip_details, check_payment)
     |
Search refund/support policy  (RAG over Chroma + OpenAI embeddings)
     |
Determine recommended action  (calculate_refund + escalation rules)
     |
Ask ONE confirming question    (LLM, references the real trip/order details)
     |
  [PAUSE — graph waits for the rider/customer to reply]
     |
Incorporate the reply -> Generate response  (LLM writes the customer-facing reply)
     |
Escalate high-risk cases       (notify_safety_team)
     |
Create support ticket          (create_support_ticket, persisted in Postgres)
```

This is a real conversation, not a one-shot form: the agent never jumps
straight from "here's your data" to "here's your refund." After it works out
category, trip/order details, and a draft resolution, it asks the rider one
specific confirming question (e.g. "just to confirm, this is your ride to
Springfield Mall where the driver never arrived — is that right, and is
there anything else about it worth mentioning?") and only finalizes the
ticket after they reply. See "Chat flow" below for how this is implemented.

## Stack

| Layer | Choice |
|---|---|
| API | FastAPI |
| Agent orchestration | LangGraph (state machine over the workflow above) + LangChain |
| LLM | OpenAI (`gpt-4o-mini` by default, configurable) |
| Structured DB | PostgreSQL (trips, orders, payments, tickets, safety incidents) |
| Vector store | Chroma (persisted to disk), OpenAI embeddings |
| Cache | Redis (caches trip/order lookups) |
| Frontend | React (Vite) — file a complaint, view the ticket dashboard |
| Infra | Docker Compose |

## Tools (bound to the agent)

- `get_trip_details(trip_id | order_id)` — trip or Eats order lookup
- `check_payment(trip_id | order_id)` — charge history, flags duplicate charges
- `calculate_refund(category, trip_id | order_id)` — policy-driven refund math
- `search_support_policy(query)` — RAG search over `backend/app/agent/policies/*.md`
- `create_support_ticket(...)` — persists the resolved/escalated ticket
- `notify_safety_team(...)` — always called for unsafe-driving complaints

## Chat flow (multi-turn, not one-shot)

The frontend's "Chat with agent" tab and two API endpoints drive a real
back-and-forth conversation instead of resolving on the first message:

- `POST /api/chat/start` — `{user_id, trip_id?, order_id?, message}`. Runs
  the graph from classification through drafting a recommendation, then the
  agent asks one confirming question and the graph **pauses**. Returns
  `{session_id, agent_message, awaiting_user: true}`.
- `POST /api/chat/{session_id}/reply` — `{message}`. Resumes the paused
  graph with the rider's reply, folds it into the final response, and
  finalizes the ticket (including escalation if applicable). Returns the
  same shape as the old `/api/complaints` response, plus `completed: true`.
- `GET /api/chat/{session_id}` — full transcript, for reloading a session or
  the ticket dashboard.

Under the hood, this uses LangGraph's `interrupt_before=["incorporate_reply"]`
(see `backend/app/agent/graph.py`) with a `MemorySaver` checkpointer keyed by
`session_id` as the thread ID — `start_conversation()` runs up to the pause,
`continue_conversation()` calls `graph.update_state(...)` then
`graph.invoke(None, config)` to resume exactly where it left off. Because
`MemorySaver` is in-process memory, conversations don't survive a backend
restart — swap in a Postgres- or Redis-backed checkpointer for real
persistence across restarts/multiple workers.

The original one-shot `POST /api/complaints` endpoint still works (kept for
backward compatibility / quick API testing) — `run_agent()` now just drives
the same paused graph and auto-supplies a generic confirmation instead of a
real user reply, so it still returns a finished ticket in a single call.

## Design notes

- The six steps in the workflow diagram are implemented as LangGraph nodes
  in `backend/app/agent/graph.py`. Retrieval and ticket-creation steps call
  tools deterministically (the business logic is well defined); classification
  and response generation call the LLM, since those require judgment.
- **Escalation rules** (`backend/app/agent/graph.py`): unsafe-driving
  complaints are *always* escalated to `notify_safety_team`, regardless of
  refund amount. Any case with a refund at/above
  `REFUND_ESCALATION_THRESHOLD_USD` (default $100) is also escalated, as are
  duplicate charges over $150. Extend `node_determine_action` to add more
  rules (e.g. refund-frequency abuse checks).
- Policy documents are plain Markdown in `backend/app/agent/policies/` — add
  or edit files there and delete the `chroma_data` volume to force
  re-embedding on next startup.
- LangGraph uses an in-memory checkpointer (`MemorySaver`) for demo purposes.
  For multi-instance production deployments, swap in a Redis- or Postgres-
  backed checkpointer.

## Running it

1. Copy the env template and add your OpenAI key:
   ```bash
   cp .env.example .env
   # edit .env and set OPENAI_API_KEY=sk-...
   ```
2. Start everything:
   ```bash
   docker compose up --build
   ```
3. Open the app:
   - Frontend: http://localhost:5173
   - API docs (Swagger): http://localhost:8000/docs

On first boot, the backend automatically creates the Postgres tables and
seeds sample trips/orders/payments (see `backend/app/seed_data.py`) covering
every issue category, so you can try the workflow immediately from the UI's
"quick-fill" dropdowns.

## Running the backend without Docker (optional)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export OPENAI_API_KEY=sk-...
export DATABASE_URL=postgresql+psycopg2://uber:uber@localhost:5432/support_agent
export REDIS_URL=redis://localhost:6379/0
uvicorn app.main:app --reload
```
(Requires a local Postgres and Redis, e.g. `docker compose up postgres redis`.)

## API quick reference

- `POST /api/complaints` — `{user_id, trip_id?, order_id?, complaint_text}` → runs the full agent workflow, returns the ticket + response.
- `GET /api/tickets` — list all tickets (dashboard feed).
- `GET /api/tickets/{id}` — a single ticket.
- `GET /api/trips`, `GET /api/orders` — seeded sample data, used by the frontend's quick-fill.

## Extending

- Add a new issue category: extend `IssueCategory` in `models.py`, add a
  policy markdown file, and add category-specific refund logic in
  `calculate_refund`.
- Swap Chroma for Pinecone/FAISS: only `backend/app/agent/rag.py` needs to
  change — the tool interface (`search_support_policy`) stays the same.
- Add human-in-the-loop review UI: the `escalated` tickets are already
  flagged in Postgres (`support_tickets.escalated`, `safety_incidents`
  table) — a review queue view can query those directly.
