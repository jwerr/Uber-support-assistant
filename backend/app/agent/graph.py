"""LangGraph workflow implementing:

    complaint -> classify -> retrieve trip/order info -> search policy
              -> determine action -> ask a confirming question
              -> [PAUSE — wait for the rider/customer to reply]
              -> incorporate reply -> generate response
              -> escalate high-risk cases to a human -> create ticket

Each step is a graph node operating on a shared `AgentState`. The six tools
(get_trip_details, check_payment, calculate_refund, search_support_policy,
create_support_ticket, notify_safety_team) are invoked from within these
nodes — deterministically where the business logic is well defined (e.g.
always check payments for a duplicate-charge complaint), and via the LLM
for judgment calls (classification, drafting the reply, escalation calls
that require weighing policy text against the specifics of the complaint).

The graph is compiled with `interrupt_before=["incorporate_reply"]`, which
is what makes this a real conversation rather than a one-shot pipeline: once
`determine_action` runs, the agent already knows the category, the trip/order
details, and the draft refund — but instead of immediately resolving the
case, it asks the rider ONE confirming question that references those real
details (and invites anything else about the ride they want to mention). The
graph then pauses. `continue_conversation()` resumes it once the rider
replies, folding their answer into the final response instead of ending on
a refund number nobody confirmed.
"""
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


def node_classify(state: AgentState) -> AgentState:
    result = classify_issue(state["complaint_text"])
    return {"category": result.category}


def node_retrieve_info(state: AgentState) -> AgentState:
    trip_id, order_id = state.get("trip_id"), state.get("order_id")
    trip_details = None
    payment_details = None

    if trip_id or order_id:
        trip_details = get_trip_details.invoke({"trip_id": trip_id, "order_id": order_id})
        payment_details = check_payment.invoke({"trip_id": trip_id, "order_id": order_id})

    return {"trip_details": trip_details, "payment_details": payment_details}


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
    """Pass-through boundary node. The graph is compiled with
    `interrupt_before=["incorporate_reply"]`, so execution pauses right
    before this runs. By the time it actually executes (on resume),
    `state["user_reply"]` has already been written via `graph.update_state`.
    Nothing else to compute here — its job is purely to mark the point where
    the paused conversation picks back up."""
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

    graph.add_node("classify", node_classify)
    graph.add_node("retrieve_info", node_retrieve_info)
    graph.add_node("search_policy", node_search_policy)
    graph.add_node("determine_action", node_determine_action)
    graph.add_node("ask_confirmation", node_ask_confirmation)
    graph.add_node("incorporate_reply", node_incorporate_reply)
    graph.add_node("generate_response", node_generate_response)
    graph.add_node("finalize_ticket", node_finalize_ticket)

    graph.set_entry_point("classify")
    graph.add_edge("classify", "retrieve_info")
    graph.add_edge("retrieve_info", "search_policy")
    graph.add_edge("search_policy", "determine_action")
    graph.add_edge("determine_action", "ask_confirmation")
    graph.add_edge("ask_confirmation", "incorporate_reply")
    graph.add_edge("incorporate_reply", "generate_response")
    graph.add_edge("generate_response", "finalize_ticket")
    graph.add_edge("finalize_ticket", END)

    # The graph pauses right before `incorporate_reply` — i.e. immediately
    # after the confirming question is composed — and waits for
    # `continue_conversation()` to supply `user_reply` and resume it.
    return graph.compile(checkpointer=MemorySaver(), interrupt_before=["incorporate_reply"])


_compiled_graph = None


def get_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph()
    return _compiled_graph


def start_conversation(
    session_id: str, user_id: str, complaint_text: str, trip_id: str | None = None, order_id: str | None = None
) -> AgentState:
    """Runs the graph from the top through `ask_confirmation`, then pauses.
    `session_id` is used as the LangGraph thread_id, so `continue_conversation`
    can resume this exact conversation later."""
    graph = get_graph()
    initial_state: AgentState = {
        "user_id": user_id,
        "trip_id": trip_id,
        "order_id": order_id,
        "complaint_text": complaint_text,
    }
    config = {"configurable": {"thread_id": session_id}}
    state = graph.invoke(initial_state, config=config)
    return state


def continue_conversation(session_id: str, user_reply: str) -> AgentState:
    """Resumes a paused conversation with the rider's reply to the
    confirming question, running it through to a finalized ticket."""
    graph = get_graph()
    config = {"configurable": {"thread_id": session_id}}
    graph.update_state(config, {"user_reply": user_reply})
    final_state = graph.invoke(None, config=config)
    return final_state


def run_agent(user_id: str, complaint_text: str, trip_id: str | None = None, order_id: str | None = None) -> AgentState:
    """One-shot helper kept for backward compatibility (e.g. the /api/complaints
    endpoint, or scripted/API testing). Internally it still goes through the
    same confirmation step, but auto-supplies a generic confirmation instead
    of pausing for a real user — new integrations should prefer the
    /api/chat/start + /api/chat/{id}/reply flow instead, which is a real
    conversation."""
    session_id = f"oneshot_{uuid.uuid4().hex[:12]}"
    start_conversation(session_id, user_id, complaint_text, trip_id, order_id)
    return continue_conversation(session_id, "Yes, that's correct — please go ahead.")
