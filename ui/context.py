"""Shared services and run state for all pages. Reuses the existing backend objects."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import streamlit as st

from config import constants as C
from config.settings import Settings, get_settings
from src.approval.approval_manager import ApprovalManager
from src.approval.audit_logger import AuditLogger
from src.database.db import init_db
from src.database.run_repository import RunRepository
from src.integrations.integration_status import integration_status


@dataclass
class Ctx:
    settings: Settings
    repo: RunRepository
    audit: AuditLogger
    approvals: ApprovalManager


@st.cache_resource(show_spinner=False)
def _services(database_url: str, data_dir: str, demo_mode: bool = False) -> tuple[RunRepository, AuditLogger, ApprovalManager]:
    init_db(database_url)
    if demo_mode:  # the hosted showcase starts empty: show the bundled real run
        from src.database.showcase import load_showcase_if_empty

        load_showcase_if_empty(database_url)
    repo = RunRepository(database_url)
    from pathlib import Path

    audit = AuditLogger(repo, Path(data_dir) / "exports" / "audit_log.jsonl")
    return repo, audit, ApprovalManager(repo, audit)


def get_ctx() -> Ctx:
    s = get_settings()
    repo, audit, approvals = _services(s.database_url, str(s.data_dir), s.demo_mode)
    return Ctx(s, repo, audit, approvals)


@st.cache_data(ttl=30, show_spinner=False)
def config_status(_settings: Settings, cache_key: str) -> dict[str, Any]:
    """Configuration-only status (no network calls)."""
    return integration_status(_settings, live=False)


def current_run_id(ctx: Ctx) -> str | None:
    rid = st.session_state.get("run_id")
    if rid and ctx.repo.run_exists(rid):
        return rid
    runs = ctx.repo.list_runs(limit=1)
    rid = runs[0]["run_id"] if runs else None
    st.session_state["run_id"] = rid
    return rid


def current_run(ctx: Ctx) -> dict | None:
    rid = current_run_id(ctx)
    return ctx.repo.get_run(rid) if rid else None


def run_status(ctx: Ctx, run_id: str) -> dict[str, Any]:
    latest = ctx.approvals.current(run_id) or {}
    actions = ctx.repo.list_actions(run_id)
    return {
        "approval": latest,
        "approval_status": latest.get("status", "none"),
        "notion": actions.get(C.ACTION_NOTION, {}),
        "gmail": actions.get(C.ACTION_GMAIL, {}),
        "events": ctx.repo.list_events(run_id),
    }


def _when(events: list[dict], *names: str) -> str | None:
    for e in reversed(events):
        if e["event"] in names:
            return (e.get("at") or "")[:16].replace("T", " ") + " UTC"
    return None


def workflow_steps(state: dict, status: dict) -> list[dict]:
    """Ordered workflow steps derived from real run data and audit events."""
    ev = status["events"]
    val = (state.get("validation_results") or {}).get("passed")
    appr = status["approval_status"]
    notion, gmail = status["notion"].get("status"), status["gmail"].get("status")
    failed_run = state.get("run_status") == "failed"

    def act_state(s):
        return {"succeeded": "done", "failed": "failed", "in_progress": "current"}.get(s, "todo")

    steps = [
        {"short": "Analysed", "title": "Reviews analysed",
         "detail": f"{len(state.get('cleaned_reviews') or [])} reviews · {_when(ev, 'analysis_completed') or ''}".strip(" ·"),
         "state": "failed" if failed_run else "done"},
        {"short": "Reports", "title": "Reports generated",
         "detail": "Weekly pulse and fee explanation",
         "state": "todo" if failed_run else "done"},
        {"short": "Validated", "title": "Validation " + ("passed" if val else "failed" if val is False else "pending"),
         "detail": "", "state": "done" if val else "failed" if val is False else "todo"},
        {"short": "Approval", "title": {"approved": "Approved", "rejected": "Rejected", "pending": "Awaiting your approval",
                                        "superseded": "Superseded"}.get(appr, "No approval request"),
         "detail": _when(ev, "approved", "rejected") or "",
         "state": {"approved": "done", "rejected": "failed", "pending": "current"}.get(appr, "todo")},
        {"short": "Notion", "title": "Notion entry " + ({"succeeded": "created", "failed": "failed"}.get(notion, "not created")),
         "detail": status["notion"].get("last_error") or _when(ev, "notion_succeeded") or "",
         "state": "skipped" if appr == "rejected" else act_state(notion)},
        {"short": "Gmail draft", "title": "Gmail draft " + ({"succeeded": "created (unsent)", "failed": "failed"}.get(gmail, "not created")),
         "detail": status["gmail"].get("last_error") or _when(ev, "gmail_draft_created") or "",
         "state": "skipped" if appr == "rejected" else act_state(gmail)},
    ]
    return steps
