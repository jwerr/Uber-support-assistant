# Policy: Lost Item

**Category:** `lost_item`

## Definition

The rider left a personal item in the vehicle after the trip ended.

## Refund calculation (enforced in code)

`calculate_refund()` returns **$0** for this category, always — it's a
logistics issue, not a billing one. No breakdown, no automatic credit,
regardless of what the rider says the item is worth. The agent's job is to
facilitate contact between rider and driver, not issue money.

## Recommended actions

1. Look up the trip via `get_trip_details` to identify the driver and
   completion time, and confirm those details with the rider.
2. Explain next steps: contact the driver via the app to arrange item
   return; a small return fee may apply if the driver has to travel to
   deliver it back.
3. Open a ticket for tracking (this happens automatically via
   `create_support_ticket` at the end of the conversation either way).

## Escalation

**Not currently automated.** Because the refund amount is always $0 for
this category, none of the code's automatic escalation rules (refund
threshold, duplicate-refund guard) will ever fire here — a `lost_item`
ticket will auto-resolve every time unless a human reviewer intervenes
manually. Use judgment to escalate if:

- The rider states the item is high-value (e.g. over $500), or
- The driver is unresponsive after 48 hours, or
- The rider incurred a verifiable cost (e.g. a replacement purchase)
  directly due to a failure to facilitate return — a discretionary goodwill
  credit up to $20 may be appropriate here, but this requires a human to
  approve and apply it manually; there is no code path for it today.

If lost-item cases end up being common enough to warrant automating any of
this, the natural place to add it is a value-estimate step before
`calculate_refund`, plus a new escalation rule in
`node_determine_action` (`backend/app/agent/graph.py`) alongside the
existing ones.
