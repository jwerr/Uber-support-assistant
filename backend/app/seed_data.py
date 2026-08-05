"""Seeds the database with sample trips, orders, and payments so the agent
has realistic data to retrieve during a demo. Safe to re-run (checks for
existing rows first).
"""
from datetime import datetime, timedelta

from app.database import SessionLocal, init_db
from app.models import Order, OrderItem, Payment, PaymentStatus, Trip, TripStatus


def seed():
    init_db()
    db = SessionLocal()
    try:
        if db.query(Trip).count() > 0:
            print("Database already seeded, skipping.")
            return

        now = datetime.utcnow()

        # --- Trip 1: driver no-show ---
        t1 = Trip(
            id="trip_no_show1",
            rider_id="user_1001",
            rider_name="Asha Rao",
            driver_id="driver_501",
            driver_name="Kevin M.",
            pickup_address="221B Baker Street, Springfield",
            dropoff_address="Springfield Mall",
            requested_pickup_address="221B Baker Street, Springfield",
            status=TripStatus.no_show,
            fare_usd=18.50,
            distance_miles=4.2,
            requested_at=now - timedelta(hours=3),
            completed_at=None,
        )

        # --- Trip 2: duplicate charge ---
        t2 = Trip(
            id="trip_dupe1",
            rider_id="user_1002",
            rider_name="Marco Diaz",
            driver_id="driver_502",
            driver_name="Priya S.",
            pickup_address="500 Elm St, Springfield",
            dropoff_address="Springfield Airport",
            requested_pickup_address="500 Elm St, Springfield",
            status=TripStatus.completed,
            fare_usd=42.00,
            distance_miles=15.1,
            requested_at=now - timedelta(days=1, hours=2),
            completed_at=now - timedelta(days=1, hours=1),
        )

        # --- Trip 3: incorrect pickup location ---
        t3 = Trip(
            id="trip_pickup1",
            rider_id="user_1003",
            rider_name="Jenna Lee",
            driver_id="driver_503",
            driver_name="Omar F.",
            pickup_address="900 Oak Ave (wrong side of street)",
            dropoff_address="Downtown Library",
            requested_pickup_address="900 Oak Ave, Main Entrance",
            status=TripStatus.completed,
            fare_usd=12.75,
            distance_miles=3.0,
            requested_at=now - timedelta(hours=5),
            completed_at=now - timedelta(hours=4, minutes=40),
        )

        # --- Trip 4: unsafe driving complaint ---
        t4 = Trip(
            id="trip_unsafe1",
            rider_id="user_1004",
            rider_name="Devon Clarke",
            driver_id="driver_504",
            driver_name="Ray T.",
            pickup_address="12 River Rd, Springfield",
            dropoff_address="Springfield Stadium",
            requested_pickup_address="12 River Rd, Springfield",
            status=TripStatus.completed,
            fare_usd=25.00,
            distance_miles=8.4,
            requested_at=now - timedelta(hours=1),
            completed_at=now - timedelta(minutes=40),
        )

        # --- Trip 5: lost item ---
        t5 = Trip(
            id="trip_lost1",
            rider_id="user_1005",
            rider_name="Sofia Ahmed",
            driver_id="driver_505",
            driver_name="Ben H.",
            pickup_address="77 Pine St, Springfield",
            dropoff_address="Springfield Convention Center",
            requested_pickup_address="77 Pine St, Springfield",
            status=TripStatus.completed,
            fare_usd=20.00,
            distance_miles=6.0,
            requested_at=now - timedelta(hours=6),
            completed_at=now - timedelta(hours=5, minutes=35),
        )

        # --- Trip 6: high-fare no-show — designed to trigger refund-threshold escalation ---
        t6 = Trip(
            id="trip_no_show2",
            rider_id="user_1007",
            rider_name="Wendy Park",
            driver_id="driver_506",
            driver_name="Luis G.",
            pickup_address="45 Harbor Blvd, Springfield",
            dropoff_address="Springfield International Airport",
            requested_pickup_address="45 Harbor Blvd, Springfield",
            status=TripStatus.no_show,
            fare_usd=120.00,
            distance_miles=28.0,
            requested_at=now - timedelta(hours=4),
            completed_at=None,
        )

        # --- Trip 7: large duplicate charge — designed to trigger the >$150 escalation rule ---
        t7 = Trip(
            id="trip_dupe2",
            rider_id="user_1008",
            rider_name="Carlos Mendez",
            driver_id="driver_507",
            driver_name="Nina V.",
            pickup_address="10 Summit Dr, Springfield",
            dropoff_address="Lakeside Resort",
            requested_pickup_address="10 Summit Dr, Springfield",
            status=TripStatus.completed,
            fare_usd=160.00,
            distance_miles=42.0,
            requested_at=now - timedelta(hours=8),
            completed_at=now - timedelta(hours=7),
        )

        # --- Trip 8: general service complaint (no policy violation, small goodwill case) ---
        t8 = Trip(
            id="trip_other1",
            rider_id="user_1009",
            rider_name="Grace Kim",
            driver_id="driver_508",
            driver_name="Sam O.",
            pickup_address="300 Market St, Springfield",
            dropoff_address="Springfield Medical Center",
            requested_pickup_address="300 Market St, Springfield",
            status=TripStatus.completed,
            fare_usd=15.00,
            distance_miles=5.0,
            requested_at=now - timedelta(hours=2),
            completed_at=now - timedelta(hours=1, minutes=45),
        )

        # --- Trip 9: disputed cancellation fee — small, single-fee, no escalation ---
        t9 = Trip(
            id="trip_feedispute1",
            rider_id="user_1011",
            rider_name="Noah Bennett",
            driver_id="driver_509",
            driver_name="Ivy C.",
            pickup_address="88 Cedar Ln, Springfield",
            dropoff_address="88 Cedar Ln, Springfield",
            requested_pickup_address="88 Cedar Ln, Springfield",
            status=TripStatus.cancelled,
            fare_usd=0.0,
            distance_miles=0.0,
            requested_at=now - timedelta(hours=1, minutes=20),
            completed_at=None,
            cancellation_fee_usd=7.50,
        )

        # --- Trip 10: disputed cleaning fee large enough to trigger the generic
        # $100 refund-threshold escalation — proves the threshold check applies
        # to the new category too, not just the original ones ---
        t10 = Trip(
            id="trip_feedispute2",
            rider_id="user_1012",
            rider_name="Layla Haddad",
            driver_id="driver_510",
            driver_name="Owen R.",
            pickup_address="14 Birchwood Ct, Springfield",
            dropoff_address="Springfield Amphitheater",
            requested_pickup_address="14 Birchwood Ct, Springfield",
            status=TripStatus.completed,
            fare_usd=22.00,
            distance_miles=7.5,
            requested_at=now - timedelta(hours=10),
            completed_at=now - timedelta(hours=9, minutes=30),
            toll_fee_usd=4.25,
            cleaning_fee_usd=125.00,
        )

        db.add_all([t1, t2, t3, t4, t5, t6, t7, t8, t9, t10])
        db.flush()

        # Payments
        p1 = Payment(trip_id=t1.id, amount_usd=18.50, status=PaymentStatus.charged,
                      charged_at=t1.requested_at, card_last4="4242")
        # Duplicate charge scenario: two charges for the same trip
        p2a = Payment(trip_id=t2.id, amount_usd=42.00, status=PaymentStatus.charged,
                      charged_at=t2.completed_at, card_last4="1881")
        p2b = Payment(trip_id=t2.id, amount_usd=42.00, status=PaymentStatus.charged,
                      charged_at=t2.completed_at + timedelta(minutes=1), card_last4="1881")
        p3 = Payment(trip_id=t3.id, amount_usd=12.75, status=PaymentStatus.charged,
                      charged_at=t3.completed_at, card_last4="9910")
        p4 = Payment(trip_id=t4.id, amount_usd=25.00, status=PaymentStatus.charged,
                      charged_at=t4.completed_at, card_last4="3345")
        p5 = Payment(trip_id=t5.id, amount_usd=20.00, status=PaymentStatus.charged,
                      charged_at=t5.completed_at, card_last4="7712")

        p6 = Payment(trip_id=t6.id, amount_usd=120.00, status=PaymentStatus.charged,
                      charged_at=t6.requested_at, card_last4="2201")
        # Second large duplicate charge scenario — refund amount exceeds the $150 auto-escalation limit
        p7a = Payment(trip_id=t7.id, amount_usd=160.00, status=PaymentStatus.charged,
                      charged_at=t7.completed_at, card_last4="6674")
        p7b = Payment(trip_id=t7.id, amount_usd=160.00, status=PaymentStatus.charged,
                      charged_at=t7.completed_at + timedelta(minutes=2), card_last4="6674")
        p8 = Payment(trip_id=t8.id, amount_usd=15.00, status=PaymentStatus.charged,
                      charged_at=t8.completed_at, card_last4="8823")

        p9 = Payment(trip_id=t9.id, amount_usd=7.50, status=PaymentStatus.charged,
                      charged_at=t9.requested_at, card_last4="3391")
        p10 = Payment(trip_id=t10.id, amount_usd=22.00 + 4.25 + 125.00, status=PaymentStatus.charged,
                       charged_at=t10.completed_at, card_last4="6602")

        db.add_all([p1, p2a, p2b, p3, p4, p5, p6, p7a, p7b, p8, p9, p10])

        # --- Order: Uber Eats missing item ---
        o1 = Order(
            id="order_missing1",
            customer_id="user_1006",
            customer_name="Tariq Nassar",
            restaurant_name="Green Bowl Kitchen",
            total_usd=34.20,
            placed_at=now - timedelta(hours=2),
            delivered_at=now - timedelta(hours=1, minutes=30),
        )
        db.add(o1)
        db.flush()

        items = [
            OrderItem(order_id=o1.id, name="Chicken Burrito Bowl", price_usd=13.50, quantity=1, delivered=True),
            OrderItem(order_id=o1.id, name="Chips & Guac", price_usd=5.50, quantity=1, delivered=False),
            OrderItem(order_id=o1.id, name="Sparkling Water", price_usd=3.00, quantity=2, delivered=True),
            OrderItem(order_id=o1.id, name="Churros", price_usd=6.20, quantity=1, delivered=False),
        ]
        db.add_all(items)

        op1 = Payment(order_id=o1.id, amount_usd=34.20, status=PaymentStatus.charged,
                      charged_at=o1.placed_at, card_last4="5566")
        db.add(op1)

        # --- Order 2: majority of items missing — triggers the >50%-missing goodwill credit ---
        o2 = Order(
            id="order_missing2",
            customer_id="user_1010",
            customer_name="Priya Nair",
            restaurant_name="Sakura Ramen House",
            total_usd=41.00,
            placed_at=now - timedelta(hours=3),
            delivered_at=now - timedelta(hours=2, minutes=25),
        )
        db.add(o2)
        db.flush()

        items2 = [
            OrderItem(order_id=o2.id, name="Tonkotsu Ramen", price_usd=16.00, quantity=1, delivered=False),
            OrderItem(order_id=o2.id, name="Gyoza (6pc)", price_usd=9.00, quantity=1, delivered=False),
            OrderItem(order_id=o2.id, name="Edamame", price_usd=5.00, quantity=1, delivered=True),
            OrderItem(order_id=o2.id, name="Green Tea", price_usd=11.00, quantity=1, delivered=False),
        ]
        db.add_all(items2)

        op2 = Payment(order_id=o2.id, amount_usd=41.00, status=PaymentStatus.charged,
                      charged_at=o2.placed_at, card_last4="4470")
        db.add(op2)

        db.commit()
        print("Seed data inserted successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
