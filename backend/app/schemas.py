from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.models import ChatSessionStatus, IssueCategory, TicketStatus


class ComplaintRequest(BaseModel):
    user_id: str = Field(..., description="Rider or customer ID filing the complaint")
    trip_id: Optional[str] = Field(None, description="Related trip ID, if this is a rideshare issue")
    order_id: Optional[str] = Field(None, description="Related Uber Eats order ID, if applicable")
    complaint_text: str = Field(..., description="Free-text description of the issue")


class ComplaintResponse(BaseModel):
    ticket_id: str
    category: IssueCategory
    response_text: str
    recommended_action: str
    refund_amount_usd: Optional[float] = None
    escalated: bool
    status: TicketStatus


class TicketOut(BaseModel):
    id: str
    user_id: str
    trip_id: Optional[str]
    order_id: Optional[str]
    category: IssueCategory
    complaint_text: str
    recommended_action: Optional[str]
    refund_amount_usd: Optional[float]
    response_text: Optional[str]
    status: TicketStatus
    escalated: bool
    created_at: datetime

    class Config:
        from_attributes = True


class ChatStartRequest(BaseModel):
    user_id: str = Field(..., description="Rider or customer ID starting the conversation")
    trip_id: Optional[str] = Field(None, description="Related trip ID, if already known (skips the ID-request step)")
    order_id: Optional[str] = Field(None, description="Related Uber Eats order ID, if already known (skips the ID-request step)")
    message: Optional[str] = Field(
        None,
        description="Optional opening message (e.g. 'Hi'). Not required — the agent greets and asks for the ride/order ID itself either way.",
    )


class ChatReplyRequest(BaseModel):
    message: str = Field(..., description="The rider/customer's reply to the agent's last message")


class ChatTurnResponse(BaseModel):
    session_id: str
    agent_message: str
    awaiting_user: bool
    completed: bool
    category: Optional[IssueCategory] = None
    ticket_id: Optional[str] = None
    refund_amount_usd: Optional[float] = None
    escalated: Optional[bool] = None
    status: Optional[TicketStatus] = None


class ChatMessageOut(BaseModel):
    role: str
    content: str
    created_at: datetime

    class Config:
        from_attributes = True


class ChatSessionOut(BaseModel):
    id: str
    user_id: str
    trip_id: Optional[str]
    order_id: Optional[str]
    category: Optional[IssueCategory]
    status: ChatSessionStatus
    ticket_id: Optional[str]
    created_at: datetime
    messages: list[ChatMessageOut] = []

    class Config:
        from_attributes = True


class TripOut(BaseModel):
    id: str
    rider_id: str
    rider_name: str
    driver_id: Optional[str]
    driver_name: Optional[str]
    pickup_address: str
    dropoff_address: str
    requested_pickup_address: Optional[str]
    status: str
    fare_usd: float
    requested_at: datetime
    completed_at: Optional[datetime]

    class Config:
        from_attributes = True
