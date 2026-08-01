from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Order, Trip
from app.schemas import TripOut

router = APIRouter(prefix="/api", tags=["reference-data"])


@router.get("/trips", response_model=list[TripOut])
def list_trips(db: Session = Depends(get_db)):
    """Lists seeded sample trips — handy for the demo UI to let a user pick
    a trip_id when filing a complaint."""
    return db.query(Trip).order_by(Trip.requested_at.desc()).all()


@router.get("/orders")
def list_orders(db: Session = Depends(get_db)):
    orders = db.query(Order).order_by(Order.placed_at.desc()).all()
    return [
        {
            "id": o.id,
            "customer_id": o.customer_id,
            "customer_name": o.customer_name,
            "restaurant_name": o.restaurant_name,
            "total_usd": o.total_usd,
        }
        for o in orders
    ]
