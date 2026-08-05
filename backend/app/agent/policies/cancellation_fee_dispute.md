# Policy: Cancellation / Toll / Cleaning / Wait-Time Fee Dispute

**Category:** `cancellation_fee_dispute`

## Definition

The rider disputes ONE specific add-on fee charged on top of the trip
fare — a cancellation fee, toll charge, cleaning fee, or wait-time fee —
rather than the fare itself or the trip experience in general. This is
distinct from `refund_request`, which is the catch-all for fare disputes
and general dissatisfaction with no single billable line item in question.

Typical phrasings: "I was charged a cancellation fee unfairly," "the toll
charge is incorrect," "a cleaning fee was added incorrectly," "I was
charged for waiting time even though the driver was late."

## Refund calculation (enforced in code)

`calculate_refund()` reads four dedicated fields on the `Trip` record —
`cancellation_fee_usd`, `toll_fee_usd`, `cleaning_fee_usd`,
`wait_time_fee_usd` — and refunds **every non-zero one in full** as its own
line item (e.g. "Cancellation fee (disputed, refunded in full): $7.50").
Unlike `incorrect_pickup`'s capped goodwill credit, these are treated as
billing line items, not goodwill gestures — if the fee is on the record and
the rider disputes it, it's refunded outright rather than partially.

If none of the four fields are non-zero for the trip (i.e. no such fee was
ever charged), the tool returns a **$0** refund with an explanation that no
disputed fee was found — the agent should tell the rider that, and suggest
they double-check which trip/charge they meant rather than implying fault.

**Not currently automated:** determining whether the fee was *legitimately*
charged (e.g. a cancellation fee is normally valid if the rider cancelled
after the driver had already been en route for several minutes). The code
has no way to evaluate the circumstances of the cancellation or wait —
it only checks whether a fee amount exists on the trip record and refunds
it if the rider disputes it. Use judgment (and the trip's `requested_at` /
`completed_at` timestamps) before assuming every dispute is legitimate; a
human reviewer should spot-check these periodically for abuse.

## Recommended actions

1. Look up the trip via `get_trip_details` and check which of the four fee
   fields are non-zero — that tells you which fee(s) are actually in play
   before you ask the rider to clarify further.
2. Let `calculate_refund` compute the itemized refund — don't manually
   estimate or negotiate a different amount.
3. If no matching fee is found on the trip, say so plainly and ask the
   rider to confirm they've named the right trip, rather than assuming they
   made an error.

## Escalation

Follows the same general rules as every other category — no
category-specific threshold exists in code:

1. **Refund-amount threshold** — if the total disputed-fee refund meets or
   exceeds `REFUND_ESCALATION_THRESHOLD_USD` ($100 default), it escalates.
   In practice individual fees are usually small, so this rarely fires
   unless multiple fees are disputed on the same trip.
2. **Duplicate-refund guard** — if a fee on this trip was already refunded
   in an earlier conversation, the new request is set to $0 and escalated
   instead of being paid out twice.

There is no dedicated "abuse pattern" detection (e.g. a rider disputing
cancellation fees on many trips) — that would need a new check similar to
the 30-day refund rate limit described in `refund_policy.md`.
