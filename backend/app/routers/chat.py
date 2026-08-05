from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agent.graph import continue_conversation, get_pending_question, start_conversation
from app.database import get_db
from app.models import ChatMessage, ChatSession, ChatSessionStatus
from app.schemas import ChatMessageOut, ChatReplyRequest, ChatSessionOut, ChatStartRequest, ChatTurnResponse

router = APIRouter(prefix="/api/chat", tags=["chat"])

FALLBACK_MESSAGE = "Thanks for reaching out — could you tell me a bit more about what happened?"


def _log_message(db: Session, session_id: str, role: str, content: str) -> None:
    db.add(ChatMessage(session_id=session_id, role=role, content=content))
    db.commit()


@router.post("/start", response_model=ChatTurnResponse)
def start_chat(payload: ChatStartRequest, db: Session = Depends(get_db)):
    """Begins a conversation. No complaint description or trip/order ID is
    required — the agent greets the rider and asks for the ride/order ID
    itself (looping back to ask again if what you give it doesn't match a
    real trip/order), then presents what it found and asks what happened.
    Only once that's answered does it classify, search policy, draft a
    resolution, and ask a confirming question. The graph pauses at whichever
    of these points it's currently at — call /reply to continue."""
    session = ChatSession(
        user_id=payload.user_id,
        trip_id=payload.trip_id,
        order_id=payload.order_id,
        status=ChatSessionStatus.active,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    if payload.message:
        _log_message(db, session.id, "user", payload.message)

    start_conversation(
        session_id=session.id,
        user_id=payload.user_id,
        trip_id=payload.trip_id,
        order_id=payload.order_id,
    )

    paused, agent_message = get_pending_question(session.id)
    agent_message = agent_message or FALLBACK_MESSAGE

    _log_message(db, session.id, "agent", agent_message)

    return ChatTurnResponse(
        session_id=session.id,
        agent_message=agent_message,
        awaiting_user=paused,
        completed=not paused,
    )


@router.post("/{session_id}/reply", response_model=ChatTurnResponse)
def reply_chat(session_id: str, payload: ChatReplyRequest, db: Session = Depends(get_db)):
    """Resumes a paused conversation with the rider/customer's latest reply.
    Depending on where the conversation currently is, this might: parse out
    a ride/order ID and move on (or loop back and ask again if it's not
    valid), or incorporate a reply to the confirming question and finalize
    the ticket. Check `awaiting_user`/`completed` on the response to see
    which happened."""
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    if session.status == ChatSessionStatus.completed:
        raise HTTPException(status_code=400, detail="This conversation has already been resolved.")

    _log_message(db, session.id, "user", payload.message)

    final_state = continue_conversation(session_id, payload.message)
    paused, agent_message = get_pending_question(session_id)

    # Ride/order id may have just been captured, or corrected — keep the
    # session row in sync even if we're not done yet.
    session.trip_id = final_state.get("trip_id") or session.trip_id
    session.order_id = final_state.get("order_id") or session.order_id
    session.category = final_state.get("category") or session.category

    if paused:
        agent_message = agent_message or FALLBACK_MESSAGE
        db.add(session)
        db.commit()
        _log_message(db, session.id, "agent", agent_message)
        return ChatTurnResponse(
            session_id=session.id,
            agent_message=agent_message,
            awaiting_user=True,
            completed=False,
            category=session.category,
        )

    agent_message = final_state.get("response_text", "")
    session.status = ChatSessionStatus.completed
    session.ticket_id = final_state.get("ticket_id")
    db.add(session)
    db.commit()

    _log_message(db, session.id, "agent", agent_message)

    return ChatTurnResponse(
        session_id=session.id,
        agent_message=agent_message,
        awaiting_user=False,
        completed=True,
        category=final_state.get("category"),
        ticket_id=final_state.get("ticket_id"),
        refund_amount_usd=final_state.get("refund_amount_usd"),
        escalated=bool(final_state.get("escalate")),
        status=final_state.get("ticket_status"),
    )


@router.get("/{session_id}", response_model=ChatSessionOut)
def get_chat(session_id: str, db: Session = Depends(get_db)):
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at)
        .all()
    )
    return ChatSessionOut(
        id=session.id,
        user_id=session.user_id,
        trip_id=session.trip_id,
        order_id=session.order_id,
        category=session.category,
        status=session.status,
        ticket_id=session.ticket_id,
        created_at=session.created_at,
        messages=[ChatMessageOut.model_validate(m) for m in messages],
    )
