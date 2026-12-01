"""Typed workflow state shared by all LangGraph nodes."""
from __future__ import annotations

from typing import Any, TypedDict


class FeedbackState(TypedDict, total=False):
    # identity and window
    run_id: str
    run_date: str
    source: str  # google_play | csv_upload
    start_date: str
    end_date: str

    # inputs and data
    input_records: list  # records supplied by CSV upload (absent for Google Play)
    collection: dict
    reviews: list
    total_reviews: int
    valid_reviews: int
    invalid_rows: list
    validation_summary: dict
    duplicates_removed: list
    outside_window: int
    cleaned_reviews: list
    sentiment_summary: dict

    # intelligence
    embedding_backend: str
    clustering: dict
    themes: list
    top_themes: list
    quotes_result: dict
    quotes: list
    fee_issue: dict
    official_sources: list
    source_validation: dict

    # generation and validation
    weekly_pulse: dict
    fee_explanation: dict
    generation_attempts: int
    validation_results: dict

    # approval and execution
    approval_status: str
    approval: dict
    notion_status: str
    gmail_status: str
    execution: dict

    # bookkeeping
    run_status: str
    error: str
    warnings: list[Any]
