"""LLM-based issue classification, mirroring the intent behind Uber's COTA
system (NLP classification of support tickets into resolution categories)."""
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from app.config import get_settings
from app.models import IssueCategory

settings = get_settings()

CATEGORY_VALUES = [c.value for c in IssueCategory]


class ClassificationResult(BaseModel):
    category: str = Field(description=f"One of: {', '.join(CATEGORY_VALUES)}")
    confidence: float = Field(description="0.0-1.0 confidence in this classification")
    reasoning: str = Field(description="One sentence explaining the classification")


CLASSIFY_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a classifier for an Uber customer support system. "
            "Classify the rider/customer complaint into exactly one category from "
            f"this fixed list: {', '.join(CATEGORY_VALUES)}. "
            "Use 'cancellation_fee_dispute' specifically when the rider is disputing ONE "
            "named add-on fee that was charged on top of the fare — a cancellation fee, "
            "toll, cleaning fee, or wait-time fee they believe is wrong or unfair. "
            "Use 'refund_request' only as a catch-all for billing/refund complaints "
            "that don't fit a more specific category (e.g. the whole fare seems too high, "
            "general dissatisfaction, no single disputed fee line item). "
            "Use 'other' if truly none apply.",
        ),
        ("human", "{complaint_text}"),
    ]
)


def classify_issue(complaint_text: str) -> ClassificationResult:
    llm = ChatOpenAI(model=settings.llm_model, api_key=settings.openai_api_key, temperature=0)
    structured_llm = llm.with_structured_output(ClassificationResult)
    chain = CLASSIFY_PROMPT | structured_llm
    result = chain.invoke({"complaint_text": complaint_text})

    if result.category not in CATEGORY_VALUES:
        result.category = IssueCategory.other.value

    return result
