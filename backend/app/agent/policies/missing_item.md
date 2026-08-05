# Policy: Uber Eats Order Missing an Item

**Category:** `missing_item`

## Definition

The customer received their Uber Eats delivery but one or more items from
the order were not included.

## Refund calculation (enforced in code)

`calculate_refund()` looks at each `OrderItem` marked `delivered=false` and
refunds its full price (`price_usd × quantity`) as its own line item — not
the entire order, unless every item happened to be missing. If the missing
items add up to **more than 50% of the order's value**, an additional
goodwill credit is added: **10% of the missing-items subtotal, capped at
$10** (not 10% of the whole order — the credit scales with what's actually
missing).

## Recommended actions

1. Confirm which items are missing via order records.
2. Let `calculate_refund` compute the itemized total — don't manually
   estimate.
3. Apologize and note the restaurant will be notified for quality tracking
   (this notification is not automated by the code — it's a suggested
   manual/process step).

## Escalation

Escalation follows the same general rule as every other category: it
triggers if the total refund meets or exceeds
`REFUND_ESCALATION_THRESHOLD_USD` ($100 by default) — there is no
missing-item-specific dollar threshold in the code. (An earlier version of
this document referenced a $50 threshold specific to this category; that
was never actually implemented — the real cutoff is the shared $100
default.)

**Not currently automated:** flagging repeated missing-item issues with the
same restaurant. The code has no restaurant-level history check — treat a
pattern of complaints about one restaurant as a manual-review signal when
you notice it in the ticket dashboard, not something the agent will catch
on its own.
