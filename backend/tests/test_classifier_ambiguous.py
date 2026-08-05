"""Runs the real classify_issue() LLM call against deliberately low-signal
complaints (see fixtures/ambiguous_complaints.json). These are NOT meant to
assert one "correct" category — that's the point of testing ambiguous input.

What actually matters for this agent's design is: (1) the classifier always
returns one of the fixed category values rather than hallucinating a new
one, and (2) low-signal complaints tend to get lower confidence scores than
a clear-cut complaint, since low confidence is exactly what should be
driving the agent to lean on its clarifying-question turn instead of
guessing. Run with `-s` to see the printed category/confidence/reasoning
for manual calibration review.

Requires a real OPENAI_API_KEY — skipped automatically otherwise.
"""
import json
import os

import pytest

from app.agent.classifier import classify_issue
from app.models import IssueCategory

pytestmark = pytest.mark.skipif(
    not os.getenv("OPENAI_API_KEY"),
    reason="requires a real OPENAI_API_KEY to call the classifier LLM",
)

_FIXTURE_PATH = os.path.join(os.path.dirname(__file__), "fixtures", "ambiguous_complaints.json")
with open(_FIXTURE_PATH) as f:
    AMBIGUOUS_COMPLAINTS = json.load(f)

CLEAR_CONTROL_COMPLAINT = "The driver never arrived at my pickup location and I waited 20 minutes."

VALID_CATEGORIES = {c.value for c in IssueCategory}


@pytest.mark.parametrize("complaint", AMBIGUOUS_COMPLAINTS)
def test_ambiguous_complaint_returns_valid_category(complaint):
    result = classify_issue(complaint)
    print(f"\n[{complaint!r}]\n  -> category={result.category} confidence={result.confidence:.2f}\n  -> reasoning={result.reasoning}")

    assert result.category in VALID_CATEGORIES
    assert 0.0 <= result.confidence <= 1.0
    assert result.reasoning.strip()


def test_ambiguous_complaints_average_confidence_below_clear_control():
    """Sanity check on calibration: a genuinely clear complaint should get
    noticeably higher confidence than the average of the ambiguous set. If
    this starts failing, the classifier prompt may need confidence-scoring
    guidance rather than just a category list."""
    control = classify_issue(CLEAR_CONTROL_COMPLAINT)
    ambiguous_scores = [classify_issue(c).confidence for c in AMBIGUOUS_COMPLAINTS]
    avg_ambiguous = sum(ambiguous_scores) / len(ambiguous_scores)

    print(f"\ncontrol confidence={control.confidence:.2f}, avg ambiguous confidence={avg_ambiguous:.2f}")
    assert control.confidence > avg_ambiguous
