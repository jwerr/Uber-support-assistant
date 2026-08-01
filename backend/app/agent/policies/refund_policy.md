# General Refund Policy

**Category:** refund_request (general / catch-all)

## Scope
Applies to general refund requests that don't cleanly fit a more specific
category (no-show, duplicate charge, missing item, etc.) — e.g., rider
disputes the fare amount, requests a refund for a cancelled trip, or is
unhappy with service quality.

## Refund tiers
- **Full refund**: confirmed billing error, confirmed no-show, confirmed
  duplicate charge, or safety-related incident.
- **Partial refund** (typically 25-50% of fare): service quality issues that
  don't involve safety or a clear billing error (e.g., driver took a
  noticeably inefficient route, AC/heat not working, minor delay).
- **No refund, goodwill credit instead**: subjective complaints with no
  policy violation, offered at agent discretion up to $10.

## Rate limits
- A rider may receive at most 3 automated refunds in a rolling 30-day
  window without human review. If `check_payment`/ticket history shows the
  rider has already received 3+ refunds in the past 30 days, **escalate**
  regardless of how clear-cut the current case seems, to guard against
  abuse.

## Recommended actions
1. Identify which tier applies based on the complaint and trip data.
2. Use `calculate_refund` to compute the exact amount.
3. Clearly state the refund amount and timeline in the response
   (5-10 business days).

## Escalation
Escalate if: refund amount exceeds the configured high-value threshold,
rider has hit the 30-day refund rate limit, or the complaint involves
allegations of fraud, discrimination, or safety.
