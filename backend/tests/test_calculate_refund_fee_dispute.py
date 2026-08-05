"""Real-database tests (SQLite, via conftest) for the new
cancellation_fee_dispute branch of calculate_refund(), following the same
approach used to verify the duplicate-refund guard: exercise the actual
tool against a real DB rather than only mocking it.
"""
from datetime import datetime, timedelta

import pytest

from app.agent.tools import calculate_refund
from app.models import IssueCategory, SupportTicket, Trip, TripStatus


def _make_trip(db, **kwargs):
    defaults = dict(
        rider_id="u_test",
        rider_name="Test Rider",
        pickup_address="A",
        dropoff_address="B",
        status=TripStatus.completed,
        fare_usd=0.0,
    )
    defaults.update(kwargs)
    trip = Trip(**defaults)
    db.add(trip)
    db.commit()
    db.refresh(trip)
    return trip


def test_single_disputed_fee_refunded_in_full(db_session):
    trip = _make_trip(
        db_session,
        id="t_fee_single",
        status=TripStatus.cancelled,
        cancellation_fee_usd=7.50,
    )
    result = calculate_refund.invoke({"category": "cancellation_fee_dispute", "trip_id": trip.id})

    assert result["eligible"] is True
    assert result["refund_amount_usd"] == 7.50
    assert len(result["breakdown"]) == 1
    assert "Cancellation fee" in result["breakdown"][0]["label"]


def test_multiple_disputed_fees_itemized_and_summed(db_session):
    trip = _make_trip(
        db_session,
        id="t_fee_multi",
        fare_usd=22.0,
        toll_fee_usd=4.25,
        cleaning_fee_usd=125.0,
    )
    result = calculate_refund.invoke({"category": "cancellation_fee_dispute", "trip_id": trip.id})

    assert result["refund_amount_usd"] == pytest.approx(129.25)
    assert len(result["breakdown"]) == 2
    labels = " ".join(b["label"] for b in result["breakdown"])
    assert "Toll" in labels and "Cleaning" in labels


def test_no_disputed_fee_on_record_returns_zero_not_eligible(db_session):
    trip = _make_trip(db_session, id="t_fee_none", fare_usd=15.0)
    result = calculate_refund.invoke({"category": "cancellation_fee_dispute", "trip_id": trip.id})

    assert result["refund_amount_usd"] == 0.0
    assert result["eligible"] is False
    assert "No disputed fee" in result["explanation"]


def test_generic_threshold_escalation_applies_to_new_category(db_session):
    """$125 cleaning fee alone should meet/exceed the $100 default threshold —
    confirms the cross-cutting escalation check in graph.py's
    node_determine_action (which reads refund_amount_usd generically) will
    fire for this category too, without any category-specific code."""
    trip = _make_trip(db_session, id="t_fee_threshold", cleaning_fee_usd=125.0)
    result = calculate_refund.invoke({"category": "cancellation_fee_dispute", "trip_id": trip.id})

    assert result["refund_amount_usd"] >= 100.0


def test_duplicate_refund_guard_blocks_second_payout(db_session):
    trip = _make_trip(
        db_session,
        id="t_fee_dup",
        status=TripStatus.cancelled,
        cancellation_fee_usd=7.50,
    )
    prior_ticket = SupportTicket(
        user_id="u_test",
        trip_id=trip.id,
        category=IssueCategory.cancellation_fee_dispute,
        complaint_text="Disputed cancellation fee",
        refund_amount_usd=7.50,
        created_at=datetime.utcnow() - timedelta(days=1),
    )
    db_session.add(prior_ticket)
    db_session.commit()

    result = calculate_refund.invoke({"category": "cancellation_fee_dispute", "trip_id": trip.id})

    assert result["refund_amount_usd"] == 0.0
    assert result["already_refunded"] is True
    assert result["prior_refund_amount_usd"] == 7.50
    assert result["prior_ticket_id"] == prior_ticket.id
