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

- `POST /api/chat/start` — `{user_id, trip_id?, order_id?, message?}`.
  Nothing about the issue is required to start — the agent greets the rider
  and asks for the ride/order ID itself (`trip_id`/`order_id` are just an
  optional shortcut, e.g. from a UI quick-fill, that skips straight past
  that question). Returns `{session_id, agent_message, awaiting_user: true,
  completed: false}`.
- `POST /api/chat/{session_id}/reply` — `{message}`. Resumes the paused
  graph with the rider's latest reply. Depending on where the conversation
  currently is, this: parses a `trip_`/`order_` ID out of the reply and
  moves on (looping back to ask again if it doesn't match a real record);
  or takes a free-text answer to "what happened" and uses it to classify
  the issue and draft a resolution; or incorporates a reply to the final
  confirming question and finalizes the ticket (including escalation if
  applicable). Check `awaiting_user`/`completed` on the response to see
  which happened.
- `GET /api/chat/{session_id}` — full transcript, for reloading a session or
  the ticket dashboard.

The intake order mirrors a real support conversation, not a form: **greet →
ask for the ride/order ID → look it up and present what was found → ask how
it went / what the problem was → classify + search policy + draft a
resolution → ask one confirming question → resolve**. Classification only
happens after the rider has actually described the problem — it does not
run upfront off of nothing.

Under the hood, this uses LangGraph with **three** interrupt points —
`interrupt_before=["capture_ride_id", "capture_problem", "incorporate_reply"]`
(see `backend/app/agent/graph.py`) — and a `MemorySaver` checkpointer keyed
by `session_id` as the thread ID. `start_conversation()` runs up to whichever
pause comes first (skipping the ID question entirely if one was already
supplied); `continue_conversation()` calls `graph.update_state(...)` then
`graph.invoke(None, config)` to resume exactly where it left off; and
`get_pending_question()` inspects the graph's current position (via
`graph.get_state(config).next`) to figure out which of the three questions —
if any — is still outstanding, and pulls the right one
(`id_request_question` / `problem_question` / `confirmation_question`) out
of the checkpointed state. The ID-capture step uses a simple regex
(`\b(trip|order)_[A-Za-z0-9_]+\b`) to pull an ID out of free text like "it's
trip_no_show1, he ran a red light", so the rider doesn't have to type the ID
and nothing else. Because `MemorySaver` is in-process memory, conversations
don't survive a backend restart — swap in a Postgres- or Redis-backed
checkpointer for real persistence across restarts/multiple workers.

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
every issue category — including two trips for `cancellation_fee_dispute`
(`trip_feedispute1`: a small single disputed cancellation fee; `trip_feedispute2`:
a disputed toll + cleaning fee combo large enough to trigger escalation) —
so you can try the workflow immediately from the UI's "quick-fill" dropdowns.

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

## Testing

```bash
cd backend
pip install -r requirements-dev.txt
pytest tests/ -v
```

- `tests/test_calculate_refund_fee_dispute.py` — runs `calculate_refund()`
  against a real throwaway SQLite database (no Postgres/Docker needed) to
  verify the `cancellation_fee_dispute` category: single-fee refunds,
  multi-fee itemization, the "no disputed fee found" case, the generic
  $100 escalation threshold firing on the new category, and the
  duplicate-refund guard blocking a second payout on the same trip.
- `tests/test_classifier_ambiguous.py` — feeds the deliberately low-signal
  complaints in `tests/fixtures/ambiguous_complaints.json` (e.g. "I need my
  money back," "the app says completed, but it is not") through the real
  `classify_issue()` LLM call. Skipped automatically unless `OPENAI_API_KEY`
  is set. These aren't meant to have one "correct" category — the point is
  confirming the classifier always returns a valid category and tends to
  score these lower-confidence than a clear-cut complaint, which is what
  should be driving the agent toward its clarifying-question turn instead
  of guessing.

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
