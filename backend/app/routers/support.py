from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agent.graph import run_agent
from app.database import get_db
from app.models import SupportTicket
from app.schemas import ComplaintRequest, ComplaintResponse, TicketOut

router = APIRouter(prefix="/api", tags=["support"])


@router.post("/complaints", response_model=ComplaintResponse)
def submit_complaint(payload: ComplaintRequest):
    """Runs the full agent workflow: classify -> retrieve info -> search
    policy -> determine action -> generate response -> escalate/ticket."""
    if not payload.trip_id and not payload.order_id:
        raise HTTPException(
            status_code=400,
            detail="Provide at least one of trip_id or order_id so the agent can look up the case.",
        )

    final_state = run_agent(
        user_id=payload.user_id,
        complaint_text=payload.complaint_text,
        trip_id=payload.trip_id,
        order_id=payload.order_id,
    )

    return ComplaintResponse(
        ticket_id=final_state["ticket_id"],
        category=final_state["category"],
        response_text=final_state["response_text"],
        recommended_action=final_state["recommended_action"],
        refund_amount_usd=final_state.get("refund_amount_usd"),
        escalated=bool(final_state.get("escalate")),
        status=final_state["ticket_status"],
    )


@router.get("/tickets", response_model=list[TicketOut])
def list_tickets(db: Session = Depends(get_db), limit: int = 50):
    tickets = (
        db.query(SupportTicket)
        .order_by(desc(SupportTicket.created_at))
        .limit(limit)
        .all()
    )
    return tickets


@router.get("/tickets/{ticket_id}", response_model=TicketOut)
def get_ticket(ticket_id: str, db: Session = Depends(get_db)):
    ticket = db.get(SupportTicket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket
