"""LangGraph workflow implementing:

    start -> greet + ask for ride/order ID (skipped if already given)
          -> [PAUSE — wait for the rider/customer to provide it]
          -> (retry the ask if it doesn't parse or doesn't match anything)
          -> retrieve trip/order info -> present what was found, ask what happened
          -> [PAUSE — wait for the rider/customer to describe the issue]
          -> classify the issue -> search policy -> determine action
          -> ask a confirming question
          -> [PAUSE — wait for the rider/customer to reply]
          -> incorporate reply -> generate response
          -> escalate high-risk cases to a human -> create ticket

This intentionally mirrors how a real support intake goes: greet, get the
ID, confirm what you're looking at, THEN ask what happened — not the other
way around. Classification only runs once the rider has actually described
the problem (in reply to "how did it go / what happened"), not before.

Each step is a graph node operating on a shared `AgentState`. The six tools
(get_trip_details, check_payment, calculate_refund, search_support_policy,
create_support_ticket, notify_safety_team) are invoked from within these
nodes — deterministically where the business logic is well defined, and via
the LLM for judgment calls (classification, drafting replies, escalation
calls that require weighing policy text against the specifics of the
complaint).

The graph is compiled with three interrupt points —
`interrupt_before=["capture_ride_id", "capture_problem", "incorporate_reply"]`
— which is what makes this a real multi-turn conversation:

1. `capture_ride_id` — pauses right after the agent asks for the ride/order
   ID (or immediately proceeds past this whole leg if one was already
   supplied, e.g. via a quick-fill shortcut in the UI). Loops back and asks
   again if the reply doesn't parse into an ID ("no_id_found") or the ID
   doesn't match a real trip/order ("not_found") — these are tracked as
   distinct `id_failure_reason` values so the retry prompt gives specific
   feedback instead of one generic "that didn't work, try again" message.
2. `capture_problem` — pauses right after the agent presents the looked-up
   trip/order details and asks how it went / what the problem was. The
   rider's reply here becomes the actual complaint text used for
   classification.
3. `incorporate_reply` — pauses right after the agent asks ONE confirming
   question referencing the real details and a draft resolution. Only after
   this replies does the agent finalize a refund and create the ticket.

`start_conversation()` drives the graph to the first pause; `continue_conversation()`
resumes from whichever pause it's currently at using the rider's latest
reply; `get_pending_question()` tells the API layer which question (if any)
is still outstanding.
"""
import re
import uuid

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from app.agent.classifier import classify_issue
from app.agent.state import AgentState
from app.agent.tools import (
    calculate_refund,
    check_payment,
    create_support_ticket,
    get_trip_details,
    notify_safety_team,
    search_support_policy,
)
from app.config import get_settings
from app.models import IssueCategory

settings = get_settings()

ALWAYS_ESCALATE_CATEGORIES = {IssueCategory.unsafe_driving.value}

ID_PATTERN = re.compile(r"\b(trip|order)_[A-Za-z0-9_]+\b", re.IGNORECASE)


def node_start_router(state: AgentState) -> AgentState:
    # Identity write (graph nodes must write to at least one channel) — this
    # node exists purely so we have somewhere to hang the entry conditional.
    return {"user_id": state["user_id"]}


def route_needs_id(state: AgentState) -> str:
    return "has_id" if (state.get("trip_id") or state.get("order_id")) else "needs_id"


GREETING_ID_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are an Uber support agent starting a new conversation. Greet the "
            "rider/customer warmly (say hi) and ask them for their ride ID or order ID "
            "so you can pull up the details — mention they can find it in their trip "
            "history or order confirmation, and that it looks like trip_xxxxxxxxxx or "
            "order_xxxxxxxxxx.\n\n"
            "Use `failure_reason` to decide how to respond — these are two DIFFERENT "
            "problems and must not get the same generic reply:\n"
            "- 'no_id_found': their last message didn't contain anything shaped like a "
            "ride or order ID at all. Skip the full greeting (already said hi) — briefly "
            "say you didn't spot an ID in that, and ask them to paste it in exactly as "
            "shown in the app (starts with trip_ or order_).\n"
            "- 'not_found': their message DID contain something shaped like an ID "
            "(`last_attempted_id`), but it doesn't match any trip or order in the "
            "system. Skip the full greeting — briefly say you looked up "
            "`last_attempted_id` specifically and couldn't find a match, and ask them to "
            "double-check for a typo or confirm it's from this account.\n"
            "- empty/none: this is the first ask — use the full warm greeting.\n"
            "Keep it to 1-2 sentences, friendly and brief.",
        ),
        ("human", "failure_reason: {failure_reason}\nlast_attempted_id: {last_attempted_id}"),
    ]
)


def node_greet_and_ask_id(state: AgentState) -> AgentState:
    llm = ChatOpenAI(model=settings.llm_model, api_key=settings.openai_api_key, temperature=0.5)
    chain = GREETING_ID_PROMPT | llm
    result = chain.invoke(
        {
            "failure_reason": state.get("id_failure_reason") or "",
            "last_attempted_id": state.get("last_attempted_id") or "n/a",
        }
    )
    return {"id_request_question": result.content}


def node_capture_ride_id(state: AgentState) -> AgentState:
    """Pass-through boundary — interrupt_before pauses right before this
    runs, so by the time it executes, state["user_reply"] already holds the
    rider's answer. Parses a trip_/order_ id out of free text, keeping any
    extra detail they included alongside it.

    Only validates FORMAT here (does the reply contain anything shaped like
    an id at all) — whether that id actually exists is checked afterward in
    node_retrieve_info, which sets its own, distinct failure reason so the
    retry prompt can tell the two apart."""
    reply = (state.get("user_reply") or "").strip()
    match = ID_PATTERN.search(reply)

    if not match:
        return {
            "id_lookup_failed": True,
            "id_failure_reason": "no_id_found",
            "trip_id": None,
            "order_id": None,
            "last_attempted_id": None,
        }

    full_id = match.group(0)
    updates: AgentState = {
        "id_lookup_failed": False,
        "id_failure_reason": None,
        "last_attempted_id": full_id,
    }
    if full_id.lower().startswith("trip_"):
        updates["trip_id"] = full_id
        updates["order_id"] = None
    else:
        updates["order_id"] = full_id
        updates["trip_id"] = None
    return updates


def route_after_capture(state: AgentState) -> str:
    return "retry" if state.get("id_lookup_failed") else "proceed"


def node_retrieve_info(state: AgentState) -> AgentState:
    """Existence check — the id passed format validation in
    node_capture_ride_id, but that only proves it was SHAPED correctly, not
    that it refers to a real trip/order. This is where that's actually
    verified against the database."""
    trip_id, order_id = state.get("trip_id"), state.get("order_id")
    trip_details = None
    payment_details = None
    lookup_failed = False
    failure_reason = None

    if trip_id or order_id:
        trip_details = get_trip_details.invoke({"trip_id": trip_id, "order_id": order_id})
        payment_details = check_payment.invoke({"trip_id": trip_id, "order_id": order_id})
        if isinstance(trip_details, dict) and trip_details.get("error"):
            lookup_failed = True
            failure_reason = "not_found"

    return {
        "trip_details": trip_details,
        "payment_details": payment_details,
        "id_lookup_failed": lookup_failed,
        "id_failure_reason": failure_reason,
    }


def route_after_retrieve(state: AgentState) -> str:
    return "retry" if state.get("id_lookup_failed") else "proceed"


PRESENT_DETAILS_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are an Uber support agent. You just looked up the rider/customer's "
            "trip or order using the ID they gave you. Briefly confirm what you found — "
            "mention concrete real details (addresses, driver name, item names, amounts, "
            "restaurant, whatever is relevant) so it's obvious you actually pulled up "
            "their case. Then ask an open question inviting them to explain how it went "
            "and what the problem was (one natural question covering both, not two "
            "separate ones). Keep it to 2-3 sentences, warm and conversational. Do not "
            "guess at what might be wrong — you don't know yet.",
        ),
        ("human", "Trip/order details: {trip_details}"),
    ]
)


def node_present_details_ask_problem(state: AgentState) -> AgentState:
    llm = ChatOpenAI(model=settings.llm_model, api_key=settings.openai_api_key, temperature=0.5)
    chain = PRESENT_DETAILS_PROMPT | llm
    result = chain.invoke({"trip_details": state.get("trip_details")})
    return {"problem_question": result.content}


def node_capture_problem(state: AgentState) -> AgentState:
    """Pass-through boundary — interrupt_before pauses right before this
    runs. The rider's reply to "how did it go / what happened" becomes the
    actual complaint text that drives classification from here on."""
    reply = (state.get("user_reply") or "").strip()
    return {"complaint_text": reply or "(no details provided)"}


def node_classify(state: AgentState) -> AgentState:
    result = classify_issue(state["complaint_text"])
    return {"category": result.category}


def node_search_policy(state: AgentState) -> AgentState:
    query = f"{state['category']}: {state['complaint_text']}"
    results = search_support_policy.invoke({"query": query})
    return {"policy_context": results}


def node_determine_action(state: AgentState) -> AgentState:
    category = state["category"]
    refund_result = calculate_refund.invoke(
        {"category": category, "trip_id": state.get("trip_id"), "order_id": state.get("order_id")}
    )

    escalate = category in ALWAYS_ESCALATE_CATEGORIES
    escalation_reason = None
    if category == IssueCategory.unsafe_driving.value:
        escalation_reason = "Unsafe driving complaints are always routed to the human safety team."

    refund_amount = refund_result.get("refund_amount_usd", 0.0)
    if refund_amount >= settings.refund_escalation_threshold_usd:
        escalate = True
        escalation_reason = (
            f"Refund amount ${refund_amount:.2f} meets/exceeds the "
            f"${settings.refund_escalation_threshold_usd:.2f} human-review threshold."
        )

    payment_details = state.get("payment_details") or {}
    if category == IssueCategory.duplicate_charge.value and payment_details.get("duplicate_amount_usd", 0) and \
            payment_details["duplicate_amount_usd"] >= 150:
        escalate = True
        escalation_reason = "Duplicate charge amount exceeds $150 auto-resolution limit."

    # A refund was already issued for this exact trip/order in an earlier
    # conversation — never auto-approve a second one, always kick it to a human.
    if refund_result.get("already_refunded"):
        escalate = True
        escalation_reason = (
            f"Duplicate refund request — ticket {refund_result.get('prior_ticket_id')} already refunded "
            f"${refund_result.get('prior_refund_amount_usd', 0):.2f} for this trip/order."
        )

    recommended_action = refund_result.get("explanation") or "Review complaint and respond with policy guidance."

    return {
        "refund_amount_usd": refund_amount,
        "refund_explanation": refund_result.get("explanation"),
        "refund_breakdown": refund_result.get("breakdown", []),
        "refund_method": refund_result.get("refund_method"),
        "refund_timeline_days": refund_result.get("refund_timeline_days"),
        "refund_eligible": refund_result.get("eligible", False),
        "recommended_action": recommended_action,
        "escalate": escalate,
        "escalation_reason": escalation_reason,
    }


CONFIRMATION_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are an Uber support agent about to resolve a complaint, but before you "
            "do, you must ask the rider/customer ONE natural, specific confirming question. "
            "This is mandatory — never skip straight to a resolution. The question should:\n"
            "1. Reference the REAL trip/order details you were given (address, driver, item "
            "names, amounts) so it's obvious you actually looked up their case, not a generic "
            "template.\n"
            "2. Confirm the key fact your draft resolution depends on (e.g. which trip they "
            "mean, that the charge really was a duplicate, what specifically felt unsafe).\n"
            "3. Invite them to add anything else relevant about the ride/order in the same "
            "reply (one open invitation, not multiple separate questions).\n"
            "Keep it to 1-3 sentences, warm and conversational. Do NOT reveal or promise a "
            "specific refund amount yet — that comes after they confirm.",
        ),
        (
            "human",
            "Complaint category: {category}\n"
            "Complaint text: {complaint_text}\n"
            "Trip/order details: {trip_details}\n"
            "Draft recommended action (internal, don't quote the dollar figure yet): {recommended_action}",
        ),
    ]
)


def node_ask_confirmation(state: AgentState) -> AgentState:
    llm = ChatOpenAI(model=settings.llm_model, api_key=settings.openai_api_key, temperature=0.5)
    chain = CONFIRMATION_PROMPT | llm
    result = chain.invoke(
        {
            "category": state["category"],
            "complaint_text": state["complaint_text"],
            "trip_details": state.get("trip_details"),
            "recommended_action": state.get("recommended_action"),
        }
    )
    return {"confirmation_question": result.content}


def node_incorporate_reply(state: AgentState) -> AgentState:
    """Pass-through boundary node. Nothing else to compute here — its job is
    purely to mark the point where the paused conversation picks back up."""
    return {"user_reply": state.get("user_reply") or "(no reply provided)"}


RESPONSE_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are an empathetic Uber customer support agent writing the final reply "
            "to a rider/customer, after they've already responded to your confirming "
            "question. Follow these rules for how refunds are communicated — this is the "
            "official refund-communication policy, not a suggestion:\n"
            "1. If `refund_eligible` is true, state the TOTAL refund amount clearly and "
            "early in the message, then briefly justify it using the itemized breakdown "
            "provided (e.g. 'that includes your $X fare and a $Y goodwill credit'). Do not "
            "just say 'you'll be refunded' without the number.\n"
            "2. Always state where the refund is going and how long it takes, using "
            "exactly the refund_method and refund_timeline_days values given — never invent "
            "a different timeline or destination.\n"
            "3. If `refund_eligible` is false, do not imply money is coming. Clearly explain "
            "why (per the recommended action / policy context) and what happens next instead.\n"
            "4. Never state a specific dollar amount, payment method, or timeline that isn't "
            "explicitly provided in the context below — no fabricated policy details.\n"
            "5. If escalated to a human/safety team, say so plainly and reassure the person "
            "it's being handled, regardless of whether a refund also applies.\n"
            "6. Acknowledge what the rider said in their reply to your confirming question — "
            "if they added new detail, react to it specifically; if they just said 'yes' or "
            "confirmed, don't ignore that they responded.\n"
            "Keep the overall reply to 4-7 sentences, warm and professional, never robotic "
            "or scripted-sounding.",
        ),
        (
            "human",
            "Complaint category: {category}\n"
            "Complaint text: {complaint_text}\n"
            "Trip/order details: {trip_details}\n"
            "Your confirming question was: {confirmation_question}\n"
            "Rider's reply: {user_reply}\n"
            "Recommended action: {recommended_action}\n"
            "Refund eligible: {refund_eligible}\n"
            "Total refund amount (USD): {refund_amount_usd}\n"
            "Refund breakdown: {refund_breakdown}\n"
            "Refund method: {refund_method}\n"
            "Refund timeline: {refund_timeline_days}\n"
            "Relevant policy context: {policy_context}\n"
            "Escalated to human: {escalate}\n"
            "Escalation reason: {escalation_reason}",
        ),
    ]
)


def node_generate_response(state: AgentState) -> AgentState:
    llm = ChatOpenAI(model=settings.llm_model, api_key=settings.openai_api_key, temperature=0.4)
    chain = RESPONSE_PROMPT | llm

    policy_summary = "\n".join(
        f"- ({p['source']}) {p['content'][:300]}" for p in (state.get("policy_context") or [])
    )
    breakdown_summary = "; ".join(
        f"{b['label']}: ${b['amount_usd']:.2f}" for b in (state.get("refund_breakdown") or [])
    ) or "none"

    result = chain.invoke(
        {
            "category": state["category"],
            "complaint_text": state["complaint_text"],
            "trip_details": state.get("trip_details"),
            "confirmation_question": state.get("confirmation_question") or "n/a",
            "user_reply": state.get("user_reply") or "n/a",
            "recommended_action": state.get("recommended_action"),
            "refund_eligible": state.get("refund_eligible", False),
            "refund_amount_usd": state.get("refund_amount_usd"),
            "refund_breakdown": breakdown_summary,
            "refund_method": state.get("refund_method") or "n/a",
            "refund_timeline_days": state.get("refund_timeline_days") or "n/a",
            "policy_context": policy_summary,
            "escalate": state.get("escalate"),
            "escalation_reason": state.get("escalation_reason"),
        }
    )
    return {"response_text": result.content}


def node_finalize_ticket(state: AgentState) -> AgentState:
    policy_summary = "\n".join(
        f"[{p['source']}] {p['content'][:300]}" for p in (state.get("policy_context") or [])
    )

    complaint_record = state["complaint_text"]
    if state.get("user_reply"):
        complaint_record += f"\n\n[Follow-up reply to \"{state.get('confirmation_question', '')}\"]: {state['user_reply']}"

    ticket_result = create_support_ticket.invoke(
        {
            "user_id": state["user_id"],
            "category": state["category"],
            "complaint_text": complaint_record,
            "recommended_action": state.get("recommended_action", ""),
            "response_text": state.get("response_text", ""),
            "trip_id": state.get("trip_id"),
            "order_id": state.get("order_id"),
            "refund_amount_usd": state.get("refund_amount_usd"),
            "policy_context": policy_summary,
            "escalated": bool(state.get("escalate")),
        }
    )

    if state.get("escalate"):
        notify_safety_team.invoke(
            {
                "ticket_id": ticket_result["ticket_id"],
                "summary": state.get("escalation_reason") or "Escalated for human review.",
                "trip_id": state.get("trip_id"),
                "severity": "high" if state["category"] == IssueCategory.unsafe_driving.value else "medium",
            }
        )

    return {"ticket_id": ticket_result["ticket_id"], "ticket_status": ticket_result["status"]}


def build_graph():
    graph = StateGraph(AgentState)

    graph.add_node("start_router", node_start_router)
    graph.add_node("greet_and_ask_id", node_greet_and_ask_id)
    graph.add_node("capture_ride_id", node_capture_ride_id)
    graph.add_node("retrieve_info", node_retrieve_info)
    graph.add_node("present_details_ask_problem", node_present_details_ask_problem)
    graph.add_node("capture_problem", node_capture_problem)
    graph.add_node("classify", node_classify)
    graph.add_node("search_policy", node_search_policy)
    graph.add_node("determine_action", node_determine_action)
    graph.add_node("ask_confirmation", node_ask_confirmation)
    graph.add_node("incorporate_reply", node_incorporate_reply)
    graph.add_node("generate_response", node_generate_response)
    graph.add_node("finalize_ticket", node_finalize_ticket)

    graph.set_entry_point("start_router")
    graph.add_conditional_edges(
        "start_router", route_needs_id, {"has_id": "retrieve_info", "needs_id": "greet_and_ask_id"}
    )
    graph.add_edge("greet_and_ask_id", "capture_ride_id")
    graph.add_conditional_edges(
        "capture_ride_id", route_after_capture, {"retry": "greet_and_ask_id", "proceed": "retrieve_info"}
    )
    graph.add_conditional_edges(
        "retrieve_info", route_after_retrieve, {"retry": "greet_and_ask_id", "proceed": "present_details_ask_problem"}
    )
    graph.add_edge("present_details_ask_problem", "capture_problem")
    graph.add_edge("capture_problem", "classify")
    graph.add_edge("classify", "search_policy")
    graph.add_edge("search_policy", "determine_action")
    graph.add_edge("determine_action", "ask_confirmation")
    graph.add_edge("ask_confirmation", "incorporate_reply")
    graph.add_edge("incorporate_reply", "generate_response")
    graph.add_edge("generate_response", "finalize_ticket")
    graph.add_edge("finalize_ticket", END)

    # Three pause points, matching a real intake conversation: get the ID,
    # find out what happened, confirm before resolving.
    return graph.compile(
        checkpointer=MemorySaver(),
        interrupt_before=["capture_ride_id", "capture_problem", "incorporate_reply"],
    )


_compiled_graph = None


def get_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph()
    return _compiled_graph


def get_pending_question(session_id: str) -> tuple[bool, str | None]:
    """Inspects a paused (or completed) conversation and returns
    (is_paused, question_to_show). Used by the API layer after every turn to
    decide whether the conversation is still going and what to say next."""
    graph = get_graph()
    config = {"configurable": {"thread_id": session_id}}
    snapshot = graph.get_state(config)
    next_nodes = snapshot.next
    if not next_nodes:
        return False, None
    if next_nodes[0] == "capture_ride_id":
        return True, snapshot.values.get("id_request_question")
    if next_nodes[0] == "capture_problem":
        return True, snapshot.values.get("problem_question")
    if next_nodes[0] == "incorporate_reply":
        return True, snapshot.values.get("confirmation_question")
    return True, None


def start_conversation(
    session_id: str, user_id: str, trip_id: str | None = None, order_id: str | None = None
) -> AgentState:
    """Runs the graph from the top until the first pause: a greeting + ID
    request if none was given, or straight to "here's what I found, what
    happened?" if it was. `session_id` is used as the LangGraph thread_id."""
    graph = get_graph()
    initial_state: AgentState = {"user_id": user_id, "trip_id": trip_id, "order_id": order_id}
    config = {"configurable": {"thread_id": session_id}}
    return graph.invoke(initial_state, config=config)


def continue_conversation(session_id: str, user_reply: str) -> AgentState:
    """Resumes a paused conversation with the rider's latest reply — this
    might resolve an ID request, resolve "what happened", resolve the
    confirming question (running through to a finalized ticket), or, if
    still not enough, pause again. Call `get_pending_question()` afterward
    to see whether it's still going."""
    graph = get_graph()
    config = {"configurable": {"thread_id": session_id}}
    graph.update_state(config, {"user_reply": user_reply})
    return graph.invoke(None, config=config)


def run_agent(user_id: str, complaint_text: str, trip_id: str | None = None, order_id: str | None = None) -> AgentState:
    """One-shot helper kept for backward compatibility (e.g. the /api/complaints
    endpoint, or scripted/API testing) — that endpoint requires a trip_id/order_id
    upfront, so this skips straight past the ID-request leg, auto-supplies
    `complaint_text` as the answer to "what happened", and auto-confirms the
    final confirming question. New integrations should prefer the
    /api/chat/start + /api/chat/{id}/reply flow instead, which is a real,
    multi-turn conversation."""
    session_id = f"oneshot_{uuid.uuid4().hex[:12]}"
    start_conversation(session_id, user_id, trip_id, order_id)

    auto_replies = [complaint_text, "Yes, that's correct — please go ahead."]
    paused, _ = get_pending_question(session_id)
    idx = 0
    while paused and idx < 5:
        reply = auto_replies[idx] if idx < len(auto_replies) else "Yes, please proceed."
        continue_conversation(session_id, reply)
        idx += 1
        paused, _ = get_pending_question(session_id)

    return get_graph().get_state({"configurable": {"thread_id": session_id}}).values
