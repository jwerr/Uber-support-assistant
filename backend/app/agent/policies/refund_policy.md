# General Refund Policy

**Category:** `refund_request` (general / catch-all) — plus cross-cutting
rules that apply to every category, documented here since they don't belong
to any one issue type.

## Scope of the catch-all category

Applies to general refund requests that don't cleanly fit a more specific
category — e.g. the rider disputes the fare amount, wants a refund for a
cancelled trip, or is generally unhappy with service quality without a
clear policy violation.

## Refund calculation for the catch-all category (enforced in code)

The actual implementation is simpler than an ideal tiered policy would be:
`calculate_refund()`'s catch-all branch always returns a **flat 30% of the
fare** as a single "general service goodwill credit" line item — there is
no logic distinguishing a confirmed billing error from a vague quality
complaint, and no $10-cap goodwill-only tier. If you want the richer,
judgment-based tiering described below to actually run, it needs to be
built into `calculate_refund()`'s `else` branch in
`backend/app/agent/tools.py` — right now it's aspirational guidance for a
human reviewing catch-all tickets, not automated behavior.

**Target policy (not yet implemented):**
- *Full refund*: confirmed billing error, or a case that should really have
  been classified into a more specific category.
- *Partial refund (25-50% of fare)*: service-quality issues without a clear
  billing error (inefficient route, AC/heat not working, minor delay).
- *Goodwill credit only, up to $10*: subjective complaints with no policy
  violation.

## Cross-cutting escalation rules (enforced in code)

These apply to **every** category, not just the catch-all one —
`node_determine_action()` in `backend/app/agent/graph.py` checks all of
them on every request:

1. **Refund-amount threshold** — any refund meeting or exceeding
   `REFUND_ESCALATION_THRESHOLD_USD` ($100 by default) escalates,
   regardless of category.
2. **Large duplicate charge** — a `duplicate_charge` refund of $150 or more
   escalates (see `duplicate_charge.md`).
3. **Duplicate-refund guard** — before approving any refund, the code
   checks whether a *prior* ticket already paid out a refund for this exact
   `trip_id`/`order_id`. If one exists, the new refund is set to **$0**, the
   case is always escalated, and the response tells the rider a refund was
   already issued (citing the earlier ticket ID and amount) instead of
   quietly re-approving it. This is category-agnostic and applies even to
   categories that don't otherwise escalate on their own (e.g. a second
   `driver_no_show` claim on the same trip).
4. **Unsafe driving** — always escalates, no threshold (see
   `unsafe_driving.md`).

## Rate limit (documented here, NOT enforced in code)

The intent — a rider shouldn't receive more than 3 automated refunds in a
rolling 30-day window without human review — is a reasonable anti-abuse
control, but there is currently **no code that counts a rider's refund
history across time and triggers this**. The duplicate-refund guard above
only catches a *second refund on the same trip/order*; it does nothing to
stop a rider from filing five *different* legitimate-looking complaints
across five different trips in a week. If this matters for your use case,
it's a real gap to close — add a check in `calculate_refund()` (or a new
tool) that counts `SupportTicket` rows for a given `user_id` with
`refund_amount_usd > 0` in the last 30 days, and escalate past the count
you choose.

## Recommended actions

1. For the catch-all category, apply the flat 30% credit the code
   computes — don't manually override it without reason.
2. Clearly state the refund amount, method, and timeline in the response
   (this is already handled by the response-generation prompt using the
   `refund_method`/`refund_timeline_days` fields `calculate_refund`
   returns).
3. If a case hits any of the cross-cutting escalation rules above, always
   defer to a human — don't let the model talk itself out of escalating.
