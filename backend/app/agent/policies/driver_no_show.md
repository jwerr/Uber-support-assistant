# Policy: Driver Did Not Arrive (No-Show)

**Category:** `driver_no_show`

## Definition

A rider requested a trip, a driver was assigned, but the driver never
arrived at the pickup location and the rider did not travel.

## Refund calculation (enforced in code)

If the trip status is `no_show`, the rider receives a **full refund of the
trip fare** — a single line item for the full `fare_usd` amount, no partial
or prorated logic. See `calculate_refund()` in `backend/app/agent/tools.py`.

## Recommended actions

1. Issue the full fare refund automatically.
2. Apologize and offer a promo credit (customer-goodwill, human discretion —
   not automated) for trips valued under $20.
3. Log a reliability flag against the driver if this is a repeated pattern
   (3+ no-shows in 30 days) for internal review. **Not currently automated**
   — there is no code that tracks or counts a driver's no-show history; this
   is guidance for a human reviewer looking at ticket history, not something
   the agent enforces.

## Escalation

Standard no-show cases do **not** require human escalation and are
auto-resolved, *unless* one of the cross-cutting rules in
`refund_policy.md` applies — most relevantly:

- The fare meets or exceeds the platform's refund-escalation threshold
  (`REFUND_ESCALATION_THRESHOLD_USD`, $100 by default).
- A refund was already issued for this exact trip in an earlier
  conversation (the duplicate-refund guard — see `refund_policy.md`).

Also escalate if the rider reports being stranded in an unsafe location or
after hours in a high-risk area — this is a judgment call for the agent to
flag manually, not something the code detects automatically.
