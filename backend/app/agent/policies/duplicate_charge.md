# Policy: Rider Charged Twice (Duplicate Charge)

**Category:** duplicate_charge

## Definition
The rider's payment method was charged more than once for what should be a
single trip or order.

## Eligibility for refund
- If `check_payment` finds two or more `charged` payments for the same
  `trip_id` (or `order_id`) with the same or near-identical amount within a
  short time window (typically under 10 minutes of each other), this is a
  confirmed duplicate charge.
- The rider is entitled to a **full refund of the duplicate amount** (i.e.,
  keep one charge, refund the rest). The original trip/order charge is not
  refunded unless the rider raises a separate, valid complaint about it.

## Recommended actions
1. Confirm the duplicate via `check_payment`.
2. Refund all charges beyond the first legitimate one using
   `calculate_refund`.
3. Apologize for the billing error and confirm the refund timeline
   (5-10 business days to the original payment method).

## Escalation
No escalation required for a standard duplicate charge under $150. Escalate
to a human billing specialist if:
- The duplicate amount exceeds $150, or
- There are more than 2 duplicate charges on the same trip/order, or
- The rider reports unauthorized charges beyond the duplicate (possible
  fraud), in which case also flag for the fraud/security team.
