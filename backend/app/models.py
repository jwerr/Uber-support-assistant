import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database import Base


def gen_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class TripStatus(str, enum.Enum):
    requested = "requested"
    driver_assigned = "driver_assigned"
    in_progress = "in_progress"
    completed = "completed"
    cancelled = "cancelled"
    no_show = "no_show"


class PaymentStatus(str, enum.Enum):
    pending = "pending"
    charged = "charged"
    refunded = "refunded"
    partially_refunded = "partially_refunded"
    failed = "failed"


class TicketStatus(str, enum.Enum):
    open = "open"
    resolved = "resolved"
    escalated = "escalated"


class IssueCategory(str, enum.Enum):
    driver_no_show = "driver_no_show"
    duplicate_charge = "duplicate_charge"
    lost_item = "lost_item"
    incorrect_pickup = "incorrect_pickup"
    unsafe_driving = "unsafe_driving"
    refund_request = "refund_request"
    missing_item = "missing_item"
    cancellation_fee_dispute = "cancellation_fee_dispute"
    other = "other"


class Trip(Base):
    __tablename__ = "trips"

    id = Column(String, primary_key=True, default=lambda: gen_id("trip"))
    rider_id = Column(String, index=True, nullable=False)
    rider_name = Column(String, nullable=False)
    driver_id = Column(String, index=True, nullable=True)
    driver_name = Column(String, nullable=True)
    pickup_address = Column(String, nullable=False)
    dropoff_address = Column(String, nullable=False)
    requested_pickup_address = Column(String, nullable=True)  # what rider originally set
    status = Column(Enum(TripStatus), default=TripStatus.completed, nullable=False)
    fare_usd = Column(Float, nullable=False, default=0.0)
    distance_miles = Column(Float, nullable=True)
    requested_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    # Individually-itemized fees that a rider can dispute without disputing
    # the whole fare (cancellation_fee_dispute category). Each defaults to 0
    # and is only non-zero on trips seeded to exercise that dispute type.
    cancellation_fee_usd = Column(Float, nullable=True, default=0.0)
    toll_fee_usd = Column(Float, nullable=True, default=0.0)
    cleaning_fee_usd = Column(Float, nullable=True, default=0.0)
    wait_time_fee_usd = Column(Float, nullable=True, default=0.0)

    payments = relationship("Payment", back_populates="trip")


class Order(Base):
    """An Uber Eats order, separate from rideshare trips."""

    __tablename__ = "orders"

    id = Column(String, primary_key=True, default=lambda: gen_id("order"))
    customer_id = Column(String, index=True, nullable=False)
    customer_name = Column(String, nullable=False)
    restaurant_name = Column(String, nullable=False)
    total_usd = Column(Float, nullable=False, default=0.0)
    placed_at = Column(DateTime, default=datetime.utcnow)
    delivered_at = Column(DateTime, nullable=True)

    items = relationship("OrderItem", back_populates="order")
    payments = relationship("Payment", back_populates="order")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(String, primary_key=True, default=lambda: gen_id("item"))
    order_id = Column(String, ForeignKey("orders.id"), nullable=False)
    name = Column(String, nullable=False)
    price_usd = Column(Float, nullable=False)
    quantity = Column(Integer, default=1)
    delivered = Column(Boolean, default=True)  # False => reported missing

    order = relationship("Order", back_populates="items")


class Payment(Base):
    __tablename__ = "payments"

    id = Column(String, primary_key=True, default=lambda: gen_id("pay"))
    trip_id = Column(String, ForeignKey("trips.id"), nullable=True)
    order_id = Column(String, ForeignKey("orders.id"), nullable=True)
    amount_usd = Column(Float, nullable=False)
    status = Column(Enum(PaymentStatus), default=PaymentStatus.charged, nullable=False)
    charged_at = Column(DateTime, default=datetime.utcnow)
    card_last4 = Column(String, nullable=True)

    trip = relationship("Trip", back_populates="payments")
    order = relationship("Order", back_populates="payments")


class SupportTicket(Base):
    __tablename__ = "support_tickets"

    id = Column(String, primary_key=True, default=lambda: gen_id("tkt"))
    user_id = Column(String, index=True, nullable=False)
    trip_id = Column(String, ForeignKey("trips.id"), nullable=True)
    order_id = Column(String, ForeignKey("orders.id"), nullable=True)
    category = Column(Enum(IssueCategory), nullable=False)
    complaint_text = Column(Text, nullable=False)
    policy_context = Column(Text, nullable=True)
    recommended_action = Column(String, nullable=True)
    refund_amount_usd = Column(Float, nullable=True)
    response_text = Column(Text, nullable=True)
    status = Column(Enum(TicketStatus), default=TicketStatus.open, nullable=False)
    escalated = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)


class ChatSessionStatus(str, enum.Enum):
    active = "active"          # agent is waiting on more turns / user input
    completed = "completed"    # resolved, ticket created


class ChatSession(Base):
    """A multi-turn conversation between a rider/customer and the support
    agent. Backs the LangGraph checkpointer thread (thread_id == this id) so
    the graph can pause for a clarifying question and resume once the user
    replies."""

    __tablename__ = "chat_sessions"

    id = Column(String, primary_key=True, default=lambda: gen_id("chat"))
    user_id = Column(String, index=True, nullable=False)
    trip_id = Column(String, ForeignKey("trips.id"), nullable=True)
    order_id = Column(String, ForeignKey("orders.id"), nullable=True)
    category = Column(Enum(IssueCategory), nullable=True)
    status = Column(Enum(ChatSessionStatus), default=ChatSessionStatus.active, nullable=False)
    ticket_id = Column(String, ForeignKey("support_tickets.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(String, primary_key=True, default=lambda: gen_id("msg"))
    session_id = Column(String, ForeignKey("chat_sessions.id"), nullable=False, index=True)
    role = Column(String, nullable=False)  # "user" | "agent"
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class SafetyIncident(Base):
    """Created whenever notify_safety_team is invoked (e.g. unsafe driving complaints)."""

    __tablename__ = "safety_incidents"

    id = Column(String, primary_key=True, default=lambda: gen_id("safety"))
    ticket_id = Column(String, ForeignKey("support_tickets.id"), nullable=False)
    trip_id = Column(String, ForeignKey("trips.id"), nullable=True)
    severity = Column(String, nullable=False, default="high")
    summary = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    acknowledged = Column(Boolean, default=False)
