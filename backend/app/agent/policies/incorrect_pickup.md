# Policy: Incorrect Pickup Location

**Category:** `incorrect_pickup`

## Definition

The driver arrived at, or the trip was logged with, a pickup location that
differs from what the rider actually requested — often causing delay, a
longer walk, or rider confusion.

## Refund calculation (enforced in code)

`calculate_refund()` compares `pickup_address` (actual) against
`requested_pickup_address` (what the rider originally set). If they differ
at all, the rider gets a goodwill credit equal to **20% of the fare, capped
at $5** — i.e. `min($5, 20% of fare)`. For fares under $25 this scales down
with the fare (e.g. a $12.75 fare yields a $2.55 credit); for fares at or
above $25 it's flat $5. This is deliberately a small, capped goodwill
gesture, not a fare-difference calculation — the code does not attempt to
estimate what the "correct" fare would have been.

**Not currently automated:** distinguishing whether the mismatch was caused
by driver/system error versus the rider's own pin placement. The code
credits *any* difference between the two addresses — it has no way to know
who was at fault. Use judgment (and the rider's own account of what
happened) before implying the credit is an admission of Uber's error.

## Recommended actions

1. Compare addresses to determine likely fault (human/agent judgment, not
   automated).
2. If a credit is warranted, it's automatically calculated as above —
   don't manually estimate a "fare difference" figure.
3. Explain clearly what happened and apologize for the inconvenience.

## Escalation

No escalation required for the standard capped credit — it's small enough
to stay under the general refund threshold in virtually all cases. Escalate
if the rider reports missing an important event due to the delay and is
requesting compensation beyond this guideline — that requires discretionary
human approval; the code has no path to award more than the capped amount
automatically.
