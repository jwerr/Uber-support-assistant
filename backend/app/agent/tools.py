"""The six tools that back the support agent. Each tool manages its own
short-lived DB session so they can be called either directly from LangGraph
nodes or bound to an LLM for tool-calling.
"""
from datetime import datetime, timedelta
from typing import Optional

from langchain_core.tools import tool

from app.config import get_settings
from app.database import SessionLocal
from app.models import (
    IssueCategory,
    Order,
    OrderItem,
    Payment,
    PaymentStatus,
    SafetyIncident,
    SupportTicket,
    TicketStatus,
    Trip,
)
from app.redis_client import cache_get_json, cache_set_json

settings = get_settings()


@tool
def get_trip_details(trip_id: Optional[str] = None, order_id: Optional[str] = None) -> dict:
    """Look up a rideshare trip or Uber Eats order by ID and return its details
    (rider/driver, addresses, fare, status, items). Pass exactly one of
    trip_id or order_id."""
    if trip_id:
        cache_key = f"trip:{trip_id}"
        cached = cache_get_json(cache_key)
        if cached:
            return cached

        db = SessionLocal()
        try:
            trip = db.get(Trip, trip_id)
            if not trip:
                return {"error": f"No trip found with id {trip_id}"}
            result = {
                "type": "trip",
                "id": trip.id,
                "rider_id": trip.rider_id,
                "rider_name": trip.rider_name,
                "driver_id": trip.driver_id,
                "driver_name": trip.driver_name,
                "pickup_address": trip.pickup_address,
                "dropoff_address": trip.dropoff_address,
                "requested_pickup_address": trip.requested_pickup_address,
                "status": trip.status.value,
                "fare_usd": trip.fare_usd,
                "distance_miles": trip.distance_miles,
                "requested_at": trip.requested_at.isoformat() if trip.requested_at else None,
                "completed_at": trip.completed_at.isoformat() if trip.completed_at else None,
                "cancellation_fee_usd": trip.cancellation_fee_usd or 0.0,
                "toll_fee_usd": trip.toll_fee_usd or 0.0,
                "cleaning_fee_usd": trip.cleaning_fee_usd or 0.0,
                "wait_time_fee_usd": trip.wait_time_fee_usd or 0.0,
            }
            cache_set_json(cache_key, result)
            return result
        finally:
            db.close()

    if order_id:
        cache_key = f"order:{order_id}"
        cached = cache_get_json(cache_key)
        if cached:
            return cached

        db = SessionLocal()
        try:
            order = db.get(Order, order_id)
            if not order:
                return {"error": f"No order found with id {order_id}"}
            items = (
                db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
            )
            result = {
                "type": "order",
                "id": order.id,
                "customer_id": order.customer_id,
                "customer_name": order.customer_name,
                "restaurant_name": order.restaurant_name,
                "total_usd": order.total_usd,
                "placed_at": order.placed_at.isoformat() if order.placed_at else None,
                "delivered_at": order.delivered_at.isoformat() if order.delivered_at else None,
                "items": [
                    {
                        "id": i.id,
                        "name": i.name,
                        "price_usd": i.price_usd,
                        "quantity": i.quantity,
                        "delivered": i.delivered,
                    }
                    for i in items
                ],
            }
            cache_set_json(cache_key, result)
            return result
        finally:
            db.close()

    return {"error": "Must provide trip_id or order_id"}


@tool
def check_payment(trip_id: Optional[str] = None, order_id: Optional[str] = None) -> dict:
    """Check payment/charge history for a trip or order, flagging duplicate
    charges (2+ charges of the same amount within a short window)."""
    db = SessionLocal()
    try:
        query = db.query(Payment)
        if trip_id:
            query = query.filter(Payment.trip_id == trip_id)
        elif order_id:
            query = query.filter(Payment.order_id == order_id)
        else:
            return {"error": "Must provide trip_id or order_id"}

        payments = query.order_by(Payment.charged_at).all()
        if not payments:
            return {"charges": [], "duplicate_detected": False}

        charges = [
            {
                "id": p.id,
                "amount_usd": p.amount_usd,
                "status": p.status.value,
                "charged_at": p.charged_at.isoformat() if p.charged_at else None,
                "card_last4": p.card_last4,
            }
            for p in payments
        ]

        duplicate_detected = False
        duplicate_amount = 0.0
        charged_only = [p for p in payments if p.status == PaymentStatus.charged]
        for i in range(len(charged_only)):
            for j in range(i + 1, len(charged_only)):
                a, b = charged_only[i], charged_only[j]
                same_amount = abs(a.amount_usd - b.amount_usd) < 0.01
                close_in_time = (
                    a.charged_at and b.charged_at and
                    abs((a.charged_at - b.charged_at)) <= timedelta(minutes=10)
                )
                if same_amount and close_in_time:
                    duplicate_detected = True
                    duplicate_amount = b.amount_usd

        return {
            "charges": charges,
            "duplicate_detected": duplicate_detected,
            "duplicate_amount_usd": duplicate_amount if duplicate_detected else None,
            "total_charged_usd": sum(p.amount_usd for p in charged_only),
        }
    finally:
        db.close()


REFUND_TIMELINE_DAYS = "5-10 business days"


def _latest_card_last4(db, trip_id: Optional[str], order_id: Optional[str]) -> Optional[str]:
    """Finds the most recent charged payment's card for refund-destination messaging."""
    query = db.query(Payment).filter(Payment.status == PaymentStatus.charged)
    query = query.filter(Payment.trip_id == trip_id) if trip_id else query.filter(Payment.order_id == order_id)
    payment = query.order_by(Payment.charged_at.desc()).first()
    return payment.card_last4 if payment else None


def _existing_refunds(db, trip_id: Optional[str], order_id: Optional[str]) -> list["SupportTicket"]:
    """Finds any PRIOR tickets (from earlier conversations) that already
    issued a refund for this same trip/order — used to block issuing a
    second refund for something already paid out."""
    if not trip_id and not order_id:
        return []
    query = db.query(SupportTicket).filter(
        SupportTicket.refund_amount_usd.isnot(None), SupportTicket.refund_amount_usd > 0
    )
    query = query.filter(SupportTicket.trip_id == trip_id) if trip_id else query.filter(SupportTicket.order_id == order_id)
    return query.order_by(SupportTicket.created_at).all()


@tool
def calculate_refund(category: str, trip_id: Optional[str] = None, order_id: Optional[str] = None) -> dict:
    """Calculate the recommended refund for a given issue category
    (driver_no_show, duplicate_charge, lost_item, incorrect_pickup,
    unsafe_driving, refund_request, missing_item, cancellation_fee_dispute)
    using trip/order/payment data. Returns a structured breakdown (not just a
    total) so the reply can itemize exactly what's being refunded, where
    it's going, and when."""
    db = SessionLocal()
    try:
        breakdown: list[dict] = []
        explanation = ""

        if category == IssueCategory.driver_no_show.value:
            trip = db.get(Trip, trip_id) if trip_id else None
            if trip:
                breakdown.append({"label": "Trip fare", "amount_usd": trip.fare_usd})
                explanation = "Full refund of fare — driver never arrived."

        elif category == IssueCategory.duplicate_charge.value:
            payments = db.query(Payment).filter(
                (Payment.trip_id == trip_id) if trip_id else (Payment.order_id == order_id)
            ).filter(Payment.status == PaymentStatus.charged).order_by(Payment.charged_at).all()
            if len(payments) > 1:
                # Refund every charge beyond the first legitimate one.
                for idx, p in enumerate(payments[1:], start=2):
                    breakdown.append({
                        "label": f"Duplicate charge #{idx} (card ending {p.card_last4})",
                        "amount_usd": p.amount_usd,
                    })
                explanation = f"Refunding {len(payments) - 1} duplicate charge(s), keeping the original charge intact."

        elif category == IssueCategory.incorrect_pickup.value:
            trip = db.get(Trip, trip_id) if trip_id else None
            if trip and trip.requested_pickup_address and trip.pickup_address != trip.requested_pickup_address:
                amount = min(5.0, round(trip.fare_usd * 0.2, 2))
                breakdown.append({"label": "Pickup-location goodwill credit", "amount_usd": amount})
                explanation = "Partial goodwill refund for pickup location discrepancy."

        elif category == IssueCategory.cancellation_fee_dispute.value:
            trip = db.get(Trip, trip_id) if trip_id else None
            if trip:
                fee_labels = [
                    ("cancellation_fee_usd", "Cancellation fee"),
                    ("toll_fee_usd", "Toll charge"),
                    ("cleaning_fee_usd", "Cleaning fee"),
                    ("wait_time_fee_usd", "Wait-time fee"),
                ]
                for field, label in fee_labels:
                    amount = getattr(trip, field, None) or 0.0
                    if amount > 0:
                        breakdown.append({"label": f"{label} (disputed, refunded in full)", "amount_usd": round(amount, 2)})
                if breakdown:
                    explanation = (
                        f"Refunding {len(breakdown)} disputed fee line item(s) in full — these are "
                        "add-on charges separate from the trip fare, so they're refunded outright "
                        "rather than as a partial goodwill credit."
                    )
                else:
                    explanation = "No disputed fee (cancellation/toll/cleaning/wait-time) found on this trip's record."

        elif category == IssueCategory.unsafe_driving.value:
            trip = db.get(Trip, trip_id) if trip_id else None
            if trip:
                breakdown.append({"label": "Trip fare (safety goodwill refund)", "amount_usd": trip.fare_usd})
                explanation = "Full refund as immediate goodwill gesture pending safety review."

        elif category == IssueCategory.missing_item.value:
            items = db.query(OrderItem).filter(OrderItem.order_id == order_id).all() if order_id else []
            missing = [i for i in items if not i.delivered]
            for i in missing:
                breakdown.append({"label": f"{i.name} (missing, x{i.quantity})", "amount_usd": round(i.price_usd * i.quantity, 2)})
            missing_total = sum(i.price_usd * i.quantity for i in missing)
            order_total = sum(i.price_usd * i.quantity for i in items) if items else 0
            if items and missing and order_total > 0 and (missing_total / order_total) > 0.5:
                credit = min(10.0, round(missing_total * 0.10, 2))
                breakdown.append({"label": "Service goodwill credit (majority of order missing)", "amount_usd": credit})
                explanation = "Refund of missing items plus goodwill credit (>50% of order missing)."
            elif missing:
                explanation = f"Refund for {len(missing)} missing item(s)."

        elif category == IssueCategory.lost_item.value:
            explanation = "No refund for lost item by default — logistics issue, ticket opened for driver contact."

        else:  # generic refund_request / other
            trip = db.get(Trip, trip_id) if trip_id else None
            if trip:
                amount = round(trip.fare_usd * 0.3, 2)
                breakdown.append({"label": "General service goodwill credit (~30% of fare)", "amount_usd": amount})
                explanation = "Partial goodwill refund (~30% of fare) for general service complaint."

        total = round(sum(b["amount_usd"] for b in breakdown), 2)

        # --- guard against issuing a second refund for something already paid out ---
        prior_tickets = _existing_refunds(db, trip_id, order_id) if total > 0 else []
        if prior_tickets:
            already_refunded_total = round(sum(t.refund_amount_usd for t in prior_tickets), 2)
            most_recent = prior_tickets[-1]
            return {
                "refund_amount_usd": 0.0,
                "currency": "USD",
                "eligible": False,
                "explanation": (
                    f"No additional refund — ${already_refunded_total:.2f} was already refunded for this "
                    f"trip/order on ticket {most_recent.id} "
                    f"({most_recent.created_at.strftime('%b %d, %Y')}). Flagged for human review instead "
                    f"of auto-approving a second refund."
                ),
                "breakdown": [],
                "refund_method": None,
                "refund_timeline_days": None,
                "already_refunded": True,
                "prior_ticket_id": most_recent.id,
                "prior_refund_amount_usd": already_refunded_total,
            }

        card_last4 = _latest_card_last4(db, trip_id, order_id) if total > 0 else None

        return {
            "refund_amount_usd": total,
            "currency": "USD",
            "eligible": total > 0,
            "explanation": explanation,
            "breakdown": breakdown,
            "refund_method": f"original payment method (card ending {card_last4})" if card_last4 else "original payment method",
            "refund_timeline_days": REFUND_TIMELINE_DAYS if total > 0 else None,
            "already_refunded": False,
        }
    finally:
        db.close()


@tool
def search_support_policy(query: str) -> list[dict]:
    """Search the support policy knowledge base (RAG over policy documents)
    for guidance relevant to the rider's issue. Returns the most relevant
    policy excerpts."""
    from app.agent.rag import search_policies  # local import avoids circular import at module load

    return search_policies(query, k=3)


@tool
def create_support_ticket(
    user_id: str,
    category: str,
    complaint_text: str,
    recommended_action: str,
    response_text: str,
    trip_id: Optional[str] = None,
    order_id: Optional[str] = None,
    refund_amount_usd: Optional[float] = None,
    policy_context: Optional[str] = None,
    escalated: bool = False,
) -> dict:
    """Create a support ticket recording the complaint, the recommended
    action, and the generated response. Returns the new ticket ID."""
    db = SessionLocal()
    try:
        ticket = SupportTicket(
            user_id=user_id,
            trip_id=trip_id,
            order_id=order_id,
            category=IssueCategory(category),
            complaint_text=complaint_text,
            policy_context=policy_context,
            recommended_action=recommended_action,
            refund_amount_usd=refund_amount_usd,
            response_text=response_text,
            status=TicketStatus.escalated if escalated else TicketStatus.resolved,
            escalated=escalated,
        )
        db.add(ticket)
        db.commit()
        db.refresh(ticket)
        return {"ticket_id": ticket.id, "status": ticket.status.value}
    finally:
        db.close()


@tool
def notify_safety_team(ticket_id: str, summary: str, trip_id: Optional[str] = None, severity: str = "high") -> dict:
    """Notify the human safety team of a high-risk incident (e.g. unsafe
    driving complaint) tied to a support ticket. Always used for safety
    complaints — this hands off the final decision to a human."""
    db = SessionLocal()
    try:
        incident = SafetyIncident(
            ticket_id=ticket_id,
            trip_id=trip_id,
            severity=severity,
            summary=summary,
        )
        db.add(incident)
        db.commit()
        db.refresh(incident)
        # In production this would also push to PagerDuty/Slack/etc.
        print(f"[SAFETY ALERT] Incident {incident.id} created for ticket {ticket_id}: {summary}")
        return {"incident_id": incident.id, "notified": True}
    finally:
        db.close()


ALL_TOOLS = [
    get_trip_details,
    check_payment,
    calculate_refund,
    search_support_policy,
    create_support_ticket,
    notify_safety_team,
]
