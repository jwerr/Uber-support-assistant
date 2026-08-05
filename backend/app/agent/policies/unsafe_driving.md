# Policy: Unsafe Driving Complaint

**Category:** `unsafe_driving`

## Definition

The rider reports the driver engaged in dangerous behavior: speeding,
harsh braking, running red lights/stop signs, distracted driving (phone
use), driving under the influence, aggressive or threatening behavior, or
any conduct that put the rider's safety at risk.

## This is a SAFETY issue, not a standard billing issue.

## Refund calculation (enforced in code)

`calculate_refund()` returns a **full refund of the trip fare** for this
category, unconditionally — one line item, "Trip fare (safety goodwill
refund)". This is framed as an immediate goodwill gesture while the safety
review is pending, not an admission of fault.

## Required actions (always, regardless of refund eligibility)

1. **Always call `notify_safety_team`** — every unsafe driving complaint is
   routed to the human safety team. This is enforced directly in code
   (`unsafe_driving` is in `ALWAYS_ESCALATE_CATEGORIES` in
   `backend/app/agent/graph.py`) — it is not left to the LLM's discretion.
2. Do not attempt to independently judge whether the driver should be
   suspended — that decision belongs to the safety team.
3. Issue the full fare refund automatically as described above.
4. Acknowledge the report with empathy; do not minimize the rider's
   experience or debate the facts of what happened.

## Escalation (enforced in code)

**Every unsafe driving complaint is escalated to a human, with no
exceptions and no threshold.** Unlike every other category, this one is
hardcoded to always escalate — it doesn't matter what the refund amount is
or how the conversation went. The agent's job is to gather trip details,
issue the refund, and hand off to the safety team with a clear summary —
not to make the final safety determination.

If the rider indicates immediate danger (e.g. ongoing threat, injury,
requires emergency services), advise them to contact local emergency
services (911 in the US) in addition to filing the report. The agent has no
way to detect this automatically from text — watch for it in the
conversation and act on it directly rather than relying on the model to
flag it.
