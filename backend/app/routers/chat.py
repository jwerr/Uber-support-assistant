from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agent.graph import continue_conversation, start_conversation
from app.database import get_db
from app.models import ChatMessage, ChatSession, ChatSessionStatus
from app.schemas import ChatMessageOut, ChatReplyRequest, ChatSessionOut, ChatStartRequest, ChatTurnResponse

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _log_message(db: Session, session_id: str, role: str, content: str) -> None:
    db.add(ChatMessage(session_id=session_id, role=role, content=content))
    db.commit()


@router.post("/start", response_model=ChatTurnResponse)
def start_chat(payload: ChatStartRequest, db: Session = Depends(get_db)):
    """Begins a conversation. The agent classifies the complaint, pulls the
    trip/order and policy context, drafts an internal recommendation, and
    then asks ONE confirming question back to the rider/customer instead of
    resolving immediately. The graph pauses there until /reply is called."""
    if not payload.trip_id and not payload.order_id:
        raise HTTPException(
            status_code=400,
            detail="Provide at least one of trip_id or order_id so the agent can look up the case.",
        )

    session = ChatSession(
        user_id=payload.user_id,
        trip_id=payload.trip_id,
        order_id=payload.order_id,
        status=ChatSessionStatus.active,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    _log_message(db, session.id, "user", payload.message)

    state = start_conversation(
        session_id=session.id,
        user_id=payload.user_id,
        complaint_text=payload.message,
        trip_id=payload.trip_id,
        order_id=payload.order_id,
    )

    agent_message = state.get("confirmation_question") or (
        "Thanks for reaching out — could you tell me a bit more about what happened?"
    )
    session.category = state.get("category")
    db.add(session)
    db.commit()

    _log_message(db, session.id, "agent", agent_message)

    return ChatTurnResponse(
        session_id=session.id,
        agent_message=agent_message,
        awaiting_user=True,
        completed=False,
        category=state.get("category"),
    )


@router.post("/{session_id}/reply", response_model=ChatTurnResponse)
def reply_chat(session_id: str, payload: ChatReplyRequest, db: Session = Depends(get_db)):
    """Resumes a paused conversation with the rider/customer's reply to the
    agent's confirming question, then runs the rest of the workflow
    (final response, escalation, ticket creation) to completion."""
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    if session.status == ChatSessionStatus.completed:
        raise HTTPException(status_code=400, detail="This conversation has already been resolved.")

    _log_message(db, session.id, "user", payload.message)

    final_state = continue_conversation(session_id, payload.message)

    agent_message = final_state.get("response_text", "")
    session.status = ChatSessionStatus.completed
    session.ticket_id = final_state.get("ticket_id")
    session.category = final_state.get("category")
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
