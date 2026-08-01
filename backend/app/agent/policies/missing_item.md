# Policy: Uber Eats Order Missing an Item

**Category:** missing_item

## Definition
The customer received their Uber Eats delivery but one or more items from
the order were not included.

## Eligibility for refund
- Look up the order via `get_trip_details` (order lookup) and identify which
  `OrderItem` rows are marked `delivered=false`.
- The customer is entitled to a **full refund of the price of each missing
  item** (not the entire order, unless every item was missing).
- If more than 50% of the order value is missing, treat it as a more
  significant service failure and additionally offer a small credit
  (10% of the order total, capped at $10) for the inconvenience.

## Recommended actions
1. Confirm which items are missing via order records.
2. Use `calculate_refund` to sum the price of missing items (+ goodwill
   credit if applicable).
3. Apologize and note the restaurant will be notified for quality tracking.

## Escalation
No escalation required for standard missing-item cases under $50. Escalate
if the refund total exceeds $50, or if the customer reports this is a
repeated issue with the same restaurant (potential restaurant-side
systemic problem worth a human review).
