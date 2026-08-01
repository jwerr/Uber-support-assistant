# Policy: Lost Item

**Category:** lost_item

## Definition
The rider left a personal item in the vehicle after the trip ended.

## Process (no refund involved by default)
1. Look up the trip via `get_trip_details` to identify the driver and
   completion time.
2. This is primarily a **logistics** issue, not a billing issue — the agent
   should facilitate contact between rider and driver, not issue a refund.
3. Create a support ticket tagged `lost_item` with the driver ID and trip
   time so a human agent (or the in-app "Contact Driver" flow) can follow up.
4. If the item is not recovered within 7 days, or if the rider incurred a
   verifiable cost (e.g., a replacement purchase) directly due to Uber's
   failure to facilitate return, a discretionary goodwill credit up to $20
   may be offered — this requires human approval.

## Recommended actions
1. Apologize and confirm trip/driver details.
2. Provide the rider next steps: contact the driver via the app to arrange
   item return; note that a small return fee may apply if the driver must
   travel to deliver the item back.
3. Open a ticket for tracking; do not calculate a refund unless a return fee
   dispute arises separately.

## Escalation
Escalate to human support if the item is high-value (rider states a value
over $500), or if the driver is unresponsive after 48 hours.
