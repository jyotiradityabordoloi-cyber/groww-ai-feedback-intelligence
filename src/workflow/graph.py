"""LangGraph workflows.

analysis graph  : collect → validate → clean → sentiment → embed → cluster → rank → quotes → fee
                  → [retrieve docs if a fee issue was identified] → generate → validate
                  → [regenerate once if validation failed and an LLM is in use] → prepare_approval → END
execution graph : execute_approved_actions → END (refuses unless the latest version is approved)

The analysis graph has no path to any external write: it always stops at
prepare_approval. Writes live only in the separate execution graph, which is
invoked after a human approves in the UI.
"""
from __future__ import annotations

import uuid
from typing import Any

from langgraph.graph import END, START, StateGraph

from src.utils.dates import today_utc, utc_now
from src.workflow.nodes import WorkflowDeps, make_nodes
from src.workflow.state import FeedbackState

MAX_GENERATION_ATTEMPTS = 2


def new_run_id() -> str:
    return f"run_{utc_now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"


def build_analysis_graph(deps: WorkflowDeps):
    n = make_nodes(deps)
    g = StateGraph(FeedbackState)
    for name in ("collect_reviews", "validate_reviews", "clean_and_deduplicate", "analyze_sentiment",
                 "generate_embeddings", "cluster_themes", "rank_themes", "extract_quotes", "detect_fee_issue",
                 "retrieve_official_docs", "generate_reports", "validate_reports", "prepare_approval", "fail"):
        g.add_node(name, n[name])

    g.add_edge(START, "collect_reviews")
    g.add_edge("collect_reviews", "validate_reviews")
    g.add_conditional_edges("validate_reviews", lambda s: "fail" if s.get("error") else "clean_and_deduplicate",
                            {"fail": "fail", "clean_and_deduplicate": "clean_and_deduplicate"})
    g.add_edge("clean_and_deduplicate", "analyze_sentiment")
    g.add_edge("analyze_sentiment", "generate_embeddings")
    g.add_edge("generate_embeddings", "cluster_themes")
    g.add_edge("cluster_themes", "rank_themes")
    g.add_edge("rank_themes", "extract_quotes")
    g.add_edge("extract_quotes", "detect_fee_issue")
    # Insufficient fee evidence skips retrieval: no speculative explanation is attempted.
    g.add_conditional_edges(
        "detect_fee_issue",
        lambda s: "retrieve_official_docs" if (s.get("fee_issue") or {}).get("status") == "identified" else "generate_reports",
        {"retrieve_official_docs": "retrieve_official_docs", "generate_reports": "generate_reports"},
    )
    g.add_edge("retrieve_official_docs", "generate_reports")
    g.add_edge("generate_reports", "validate_reports")

    def after_validation(s: FeedbackState) -> str:
        if s["validation_results"]["passed"]:
            return "prepare_approval"
        if deps.llm is not None and s.get("generation_attempts", 0) < MAX_GENERATION_ATTEMPTS:
            return "generate_reports"
        # Still failing: hand to the human with failures visible; approval is blocked until fixed.
        return "prepare_approval"

    g.add_conditional_edges("validate_reports", after_validation,
                            {"generate_reports": "generate_reports", "prepare_approval": "prepare_approval"})
    g.add_edge("prepare_approval", END)
    g.add_edge("fail", END)
    return g.compile()


def build_execution_graph(deps: WorkflowDeps):
    n = make_nodes(deps)
    g = StateGraph(FeedbackState)
    g.add_node("execute_approved_actions", n["execute_approved_actions"])
    g.add_edge(START, "execute_approved_actions")
    g.add_edge("execute_approved_actions", END)
    return g.compile()


def run_analysis(deps: WorkflowDeps, source: str, records: list[dict[str, Any]] | None = None,
                 start_date: str | None = None, end_date: str | None = None, run_id: str | None = None) -> dict:
    state: FeedbackState = {
        "run_id": run_id or new_run_id(),
        "run_date": today_utc().isoformat(),
        "source": source,
        "generation_attempts": 0,
    }
    if records is not None:
        state["input_records"] = records
    if start_date:
        state["start_date"] = start_date
    if end_date:
        state["end_date"] = end_date
    return build_analysis_graph(deps).invoke(state)


def execute_approved(deps: WorkflowDeps, run_id: str) -> dict:
    return build_execution_graph(deps).invoke({"run_id": run_id})
