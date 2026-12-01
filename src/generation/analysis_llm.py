"""Optional LLM helpers used during analysis (theme naming, fee-confusion wording).

Both only *describe* evidence that deterministic code already selected; counts,
IDs and evidence never come from the model.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from src.generation.groq_client import JSONLLM
from src.utils.text_utils import sanitize_for_prompt


class ThemeName(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=5, max_length=400)


class FeeDescription(BaseModel):
    confusion_description: str = Field(min_length=10, max_length=600)
    supporting_review_ids: list[str] = Field(default_factory=list)


def make_theme_namer(llm: JSONLLM):
    def namer(theme: dict[str, Any]) -> dict[str, str]:
        texts = theme.get("naming_samples") or [ex["review_text"] for ex in theme["supporting_examples"]]
        samples = "\n".join(f"- {sanitize_for_prompt(t, 300)}" for t in texts)
        out = llm.complete_json(
            "theme_extraction",
            {
                "keywords": ", ".join(theme["keywords"]),
                "review_count": theme["review_count"],
                "sentiment": theme["sentiment_distribution"],
                "samples": samples,
            },
            ThemeName,
        )
        return out.model_dump()

    return namer


def make_fee_describer(llm: JSONLLM):
    def describer(result: dict[str, Any], evidence: list[dict[str, Any]]) -> dict[str, Any]:
        lines = "\n".join(
            f"[{e['review_id']}] {sanitize_for_prompt(e['review_text'], 400)}" for e in evidence[:20]
        )
        out = llm.complete_json(
            "fee_detection", {"fee_name": result["fee_name"], "evidence": lines}, FeeDescription
        )
        return out.model_dump()

    return describer
