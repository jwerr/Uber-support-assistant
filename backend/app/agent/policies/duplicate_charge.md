# Policy: Rider Charged Twice (Duplicate Charge)

**Category:** `duplicate_charge`

## Definition

The rider's payment method was charged more than once for what should be a
single trip or order. (This is a different concept from a *duplicate
refund* — see the note at the bottom.)

## Refund calculation (enforced in code)

`check_payment()` flags a duplicate when two or more `charged` payments on
the same `trip_id`/`order_id` have the same amount within a 10-minute
window. `calculate_refund()` then refunds **every charge after the first
one** — if there were 3 charges of $20 each, the rider gets $40 back (2 of
the 3), and the original charge is kept intact. This is a full refund of
the excess, not a partial/prorated amount.

## Recommended actions

1. Confirm the duplicate via `check_payment`.
2. Refund all charges beyond the first legitimate one via
   `calculate_refund`.
3. Apologize for the billing error and confirm the refund timeline
   (5-10 business days to the original payment method).

## Escalation (enforced in code)

The duplicate-amount refund escalates to a human if it meets or exceeds
**$150** (`node_determine_action` in `backend/app/agent/graph.py`), or if it
crosses the general `REFUND_ESCALATION_THRESHOLD_USD` threshold like any
other category.

**Not currently automated:** escalating specifically because there are
"more than 2 duplicate charges" on one trip — the code only looks at the
refunded dollar amount, not the count of duplicate charges. If a fraud
pattern shows several charges but each stays under the $150 combined
threshold, it will not auto-escalate today. Treat "3+ duplicate charges" as
a manual-review signal for now, not a guaranteed trigger.

Also escalate if the rider reports unauthorized charges beyond the
duplicate (possible fraud) — flag for the fraud/security team; this is a
judgment call, not something `check_payment` detects.

## Duplicate charge vs. duplicate refund

This document covers the rider being *charged* twice for one trip/order —
the fix is refunding the excess charge. Separately, `refund_policy.md`
describes the **duplicate-refund guard**, which stops the agent from
*refunding* the same trip/order twice across two different conversations
(e.g. the rider files the same no-show complaint again a week later). The
two mechanisms are unrelated and both apply regardless of category.
