"""Tests for the two distinct ID-validation failure paths:

- node_capture_ride_id: FORMAT check — does the reply contain anything
  shaped like a trip_/order_ id at all?
- node_retrieve_info: EXISTENCE check — does that id actually match a real
  trip/order in the database?

Before this change both failures set the same `id_lookup_failed` flag with
no way to tell them apart, so the retry prompt always said the same generic
"that didn't match anything" regardless of whether the rider typed
gibberish or a real-looking-but-wrong id. These tests lock in that the two
cases now produce distinct `id_failure_reason` values.
"""
from app.agent.graph import node_capture_ride_id, node_retrieve_info
from app.models import Trip, TripStatus


def test_capture_ride_id_no_id_shaped_text_in_reply():
    state = {"user_reply": "hey there, just checking in about something"}
    result = node_capture_ride_id(state)

    assert result["id_lookup_failed"] is True
    assert result["id_failure_reason"] == "no_id_found"
    assert result["trip_id"] is None
    assert result["order_id"] is None
    assert result["last_attempted_id"] is None


def test_capture_ride_id_valid_shaped_trip_id_parses_clean():
    state = {"user_reply": "it's trip_abc12345, thanks"}
    result = node_capture_ride_id(state)

    assert result["id_lookup_failed"] is False
    assert result["id_failure_reason"] is None
    assert result["trip_id"] == "trip_abc12345"
    assert result["order_id"] is None
    assert result["last_attempted_id"] == "trip_abc12345"


def test_capture_ride_id_valid_shaped_order_id_parses_clean():
    state = {"user_reply": "order_zz98765"}
    result = node_capture_ride_id(state)

    assert result["order_id"] == "order_zz98765"
    assert result["trip_id"] is None
    assert result["id_lookup_failed"] is False


def test_retrieve_info_real_trip_succeeds(db_session):
    trip = Trip(
        id="t_id_valid",
        rider_id="u_test",
        rider_name="Test Rider",
        pickup_address="A",
        dropoff_address="B",
        status=TripStatus.completed,
        fare_usd=10.0,
    )
    db_session.add(trip)
    db_session.commit()

    result = node_retrieve_info({"trip_id": "t_id_valid", "order_id": None})

    assert result["id_lookup_failed"] is False
    assert result["id_failure_reason"] is None
    assert result["trip_details"]["id"] == "t_id_valid"


def test_retrieve_info_well_formed_but_nonexistent_id():
    """This is the crucial distinction from the format-only check: the id
    is perfectly well-formed (matches ID_PATTERN, would pass
    node_capture_ride_id cleanly) but doesn't exist in the database — must
    be tagged "not_found", NOT "no_id_found"."""
    result = node_retrieve_info({"trip_id": "trip_does_not_exist_99", "order_id": None})

    assert result["id_lookup_failed"] is True
    assert result["id_failure_reason"] == "not_found"
    assert result["trip_details"]["error"]
