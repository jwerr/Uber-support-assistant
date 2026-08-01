# Policy: Incorrect Pickup Location

**Category:** incorrect_pickup

## Definition
The driver arrived at, or the trip was logged with, a pickup location that
differs from what the rider actually requested — often causing delay, a
longer walk, or rider confusion.

## Eligibility for refund
- Compare `pickup_address` (actual) against `requested_pickup_address`
  (what the rider set) using `get_trip_details`.
- If they differ meaningfully (different address, wrong side of the street
  causing a documented delay, etc.) and the rider incurred an extra wait or
  a higher fare due to added distance/time, a **partial refund** is
  appropriate — typically the fare difference or a flat $5 goodwill credit,
  whichever is greater and reasonable relative to the total fare.
- If the discrepancy was caused by the rider's own pin placement (no system
  or driver error), no refund is warranted — just a clear explanation.

## Recommended actions
1. Compare addresses to determine fault.
2. If Uber/driver error caused a delay or detour, calculate a partial refund
   (do not exceed the trip fare).
3. Explain clearly what happened and apologize for the inconvenience.

## Escalation
No escalation required unless the rider reports missing an important event
due to the delay and is requesting compensation beyond the standard partial
refund guideline — route that to a human agent for discretionary approval.
