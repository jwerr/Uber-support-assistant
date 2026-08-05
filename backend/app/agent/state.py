from typing import Optional, TypedDict


class AgentState(TypedDict, total=False):
    # --- inputs ---
    user_id: str
    trip_id: Optional[str]
    order_id: Optional[str]
    complaint_text: str

    # --- classification ---
    category: str  # IssueCategory value

    # --- ride/order ID collection turn (graph pauses here if no ID was given) ---
    id_request_question: Optional[str]
    id_lookup_failed: bool
    # Why the last attempt failed, so the retry prompt can be specific instead
    # of one generic message: "no_id_found" (the reply didn't contain
    # anything shaped like a trip_/order_ id) vs "not_found" (it was shaped
    # like a valid id, but no matching trip/order exists in the system).
    id_failure_reason: Optional[str]
    # The raw id-shaped string extracted from the rider's last reply, kept
    # around so a "not_found" retry prompt can echo back exactly what was
    # looked up (e.g. "I couldn't find trip_zz999") instead of being vague.
    last_attempted_id: Optional[str]

    # --- "here's what I found, what happened?" turn ---
    problem_question: Optional[str]

    # --- retrieval ---
    trip_details: Optional[dict]
    payment_details: Optional[dict]
    policy_context: list[dict]

    # --- decision ---
    refund_amount_usd: Optional[float]
    refund_explanation: Optional[str]
    refund_breakdown: list[dict]
    refund_method: Optional[str]
    refund_timeline_days: Optional[str]
    refund_eligible: bool
    recommended_action: str
    escalate: bool
    escalation_reason: Optional[str]

    # --- clarifying-question turn (graph pauses here for user input) ---
    confirmation_question: Optional[str]
    user_reply: Optional[str]

    # --- output ---
    response_text: str
    ticket_id: Optional[str]
    ticket_status: Optional[str]
