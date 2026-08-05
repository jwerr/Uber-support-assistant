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
