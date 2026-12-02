"""Persistence for workflow runs, approvals, integration actions and audit events."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, select

from config import constants as C
from src.database.db import session_scope
from src.database.models import (
    Approval,
    AuditEvent,
    IntegrationAction,
    ReviewRecord,
    Run,
    ThemeRecord,
    UserSetting,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _approval_dict(a: Approval) -> dict[str, Any]:
    return {
        "run_id": a.run_id,
        "version": a.version,
        "content_hash": a.content_hash,
        "content": a.content,
        "status": a.status,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "decided_at": a.decided_at.isoformat() if a.decided_at else None,
        "decided_by": a.decided_by,
        "note": a.note,
    }


def _action_dict(a: IntegrationAction) -> dict[str, Any]:
    return {
        "run_id": a.run_id,
        "action_type": a.action_type,
        "status": a.status,
        "content_hash": a.content_hash,
        "external_id": a.external_id,
        "external_url": a.external_url,
        "attempts": a.attempts,
        "last_error": a.last_error,
        "updated_at": a.updated_at.isoformat() if a.updated_at else None,
    }


class RunRepository:
    def __init__(self, database_url: str | None = None):
        self.database_url = database_url

    # ------------------------------------------------------------------ runs
    def create_run(self, run_id: str, source: str) -> None:
        with session_scope(self.database_url) as s:
            if s.get(Run, run_id) is None:
                s.add(Run(run_id=run_id, source=source, status="created"))

    def save_run_result(self, run_id: str, state: dict[str, Any]) -> None:
        """Persist the serialisable workflow state plus normalised review/theme rows."""
        with session_scope(self.database_url) as s:
            run = s.get(Run, run_id)
            if run is None:
                run = Run(run_id=run_id, source=state.get("source", "unknown"))
                s.add(run)
            run.start_date = state.get("start_date")
            run.end_date = state.get("end_date")
            run.total_reviews = int(state.get("total_reviews", 0) or 0)
            run.valid_reviews = int(state.get("valid_reviews", 0) or 0)
            run.analyzed_reviews = len(state.get("cleaned_reviews") or [])
            run.top_themes = [t.get("name") for t in (state.get("top_themes") or [])]
            run.fee_issue_status = (state.get("fee_issue") or {}).get("status")
            run.status = state.get("run_status", "awaiting_approval")
            run.error = state.get("error")
            run.result = state

            s.execute(delete(ReviewRecord).where(ReviewRecord.run_id == run_id))
            s.execute(delete(ThemeRecord).where(ThemeRecord.run_id == run_id))
            s.flush()
            for r in state.get("cleaned_reviews") or []:
                s.add(
                    ReviewRecord(
                        run_id=run_id,
                        review_id=r["review_id"],
                        review_text=r["review_text"],
                        rating=int(r["rating"]),
                        review_date=r["review_date"],
                        source=r.get("source", ""),
                        sentiment=r.get("sentiment"),
                        theme_id=r.get("theme_id"),
                    )
                )
            for t in state.get("themes") or []:
                s.add(
                    ThemeRecord(
                        run_id=run_id,
                        theme_id=t["theme_id"],
                        name=t["name"],
                        description=t.get("description"),
                        review_count=t["review_count"],
                        percentage=t["percentage"],
                        priority_score=t.get("priority_score", 0.0),
                        rank=t.get("rank", 0),
                        payload=t,
                    )
                )

    def update_run_status(self, run_id: str, status: str) -> None:
        with session_scope(self.database_url) as s:
            run = s.get(Run, run_id)
            if run:
                run.status = status

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with session_scope(self.database_url) as s:
            run = s.get(Run, run_id)
            return dict(run.result or {}) if run else None

    def run_exists(self, run_id: str) -> bool:
        with session_scope(self.database_url) as s:
            return s.get(Run, run_id) is not None

    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        with session_scope(self.database_url) as s:
            rows = s.execute(select(Run).order_by(Run.created_at.desc()).limit(limit)).scalars().all()
            out = []
            for r in rows:
                actions = {
                    a.action_type: _action_dict(a)
                    for a in s.execute(
                        select(IntegrationAction).where(IntegrationAction.run_id == r.run_id)
                    ).scalars()
                }
                latest = s.execute(
                    select(Approval).where(Approval.run_id == r.run_id).order_by(Approval.version.desc())
                ).scalars().first()
                out.append(
                    {
                        "run_id": r.run_id,
                        "created_at": r.created_at.isoformat() if r.created_at else None,
                        "source": r.source,
                        "period": f"{r.start_date} → {r.end_date}",
                        "total_reviews": r.total_reviews,
                        "analyzed_reviews": r.analyzed_reviews,
                        "top_themes": r.top_themes or [],
                        "fee_issue_status": r.fee_issue_status,
                        "status": r.status,
                        "approval_status": latest.status if latest else "none",
                        "notion": actions.get(C.ACTION_NOTION, {}),
                        "gmail": actions.get(C.ACTION_GMAIL, {}),
                    }
                )
            return out

    # ------------------------------------------------------------- approvals
    def add_approval_version(self, run_id: str, content: dict, content_hash: str) -> dict[str, Any]:
        """Store a new content version. Any earlier pending/approved version is superseded."""
        with session_scope(self.database_url) as s:
            existing = s.execute(
                select(Approval).where(Approval.run_id == run_id).order_by(Approval.version.desc())
            ).scalars().all()
            for a in existing:
                if a.status in (C.APPROVAL_PENDING, C.APPROVAL_APPROVED):
                    a.status = C.APPROVAL_SUPERSEDED
                    a.decided_at = a.decided_at or _now()
            version = (existing[0].version + 1) if existing else 1
            row = Approval(
                run_id=run_id,
                version=version,
                content_hash=content_hash,
                content=content,
                status=C.APPROVAL_PENDING,
            )
            s.add(row)
            s.flush()
            return _approval_dict(row)

    def latest_approval(self, run_id: str) -> dict[str, Any] | None:
        with session_scope(self.database_url) as s:
            row = s.execute(
                select(Approval).where(Approval.run_id == run_id).order_by(Approval.version.desc())
            ).scalars().first()
            return _approval_dict(row) if row else None

    def list_approvals(self, run_id: str) -> list[dict[str, Any]]:
        with session_scope(self.database_url) as s:
            rows = s.execute(
                select(Approval).where(Approval.run_id == run_id).order_by(Approval.version)
            ).scalars().all()
            return [_approval_dict(r) for r in rows]

    def set_approval_status(
        self, run_id: str, version: int, status: str, decided_by: str | None = None, note: str | None = None
    ) -> dict[str, Any]:
        with session_scope(self.database_url) as s:
            row = s.execute(
                select(Approval).where(Approval.run_id == run_id, Approval.version == version)
            ).scalars().one()
            row.status = status
            row.decided_at = _now()
            row.decided_by = decided_by
            row.note = note
            s.flush()
            return _approval_dict(row)

    # --------------------------------------------------- integration actions
    def get_action(self, run_id: str, action_type: str) -> dict[str, Any] | None:
        with session_scope(self.database_url) as s:
            row = s.execute(
                select(IntegrationAction).where(
                    IntegrationAction.run_id == run_id, IntegrationAction.action_type == action_type
                )
            ).scalars().first()
            return _action_dict(row) if row else None

    def begin_action(self, run_id: str, action_type: str, content_hash: str) -> dict[str, Any]:
        """Mark an action in progress. Returns the row (existing successes are returned unchanged)."""
        with session_scope(self.database_url) as s:
            row = s.execute(
                select(IntegrationAction).where(
                    IntegrationAction.run_id == run_id, IntegrationAction.action_type == action_type
                )
            ).scalars().first()
            if row is None:
                row = IntegrationAction(run_id=run_id, action_type=action_type, attempts=0)
                s.add(row)
            if row.status == C.ACTION_SUCCEEDED:
                return _action_dict(row)
            row.status = C.ACTION_IN_PROGRESS
            row.content_hash = content_hash
            row.attempts = (row.attempts or 0) + 1
            row.last_error = None
            s.flush()
            return _action_dict(row)

    def finish_action(
        self,
        run_id: str,
        action_type: str,
        *,
        status: str,
        external_id: str | None = None,
        external_url: str | None = None,
        error: str | None = None,
    ) -> dict[str, Any]:
        with session_scope(self.database_url) as s:
            row = s.execute(
                select(IntegrationAction).where(
                    IntegrationAction.run_id == run_id, IntegrationAction.action_type == action_type
                )
            ).scalars().one()
            row.status = status
            if external_id:
                row.external_id = external_id
            if external_url:
                row.external_url = external_url
            row.last_error = error
            s.flush()
            return _action_dict(row)

    def list_actions(self, run_id: str) -> dict[str, dict[str, Any]]:
        with session_scope(self.database_url) as s:
            rows = s.execute(select(IntegrationAction).where(IntegrationAction.run_id == run_id)).scalars()
            return {r.action_type: _action_dict(r) for r in rows}

    # --------------------------------------------------------- user settings
    def get_setting(self, user_id: str, key: str) -> str | None:
        with session_scope(self.database_url) as s:
            row = s.execute(
                select(UserSetting).where(UserSetting.user_id == user_id, UserSetting.key == key)
            ).scalars().first()
            return row.value if row else None

    def set_setting(self, user_id: str, key: str, value: str) -> None:
        with session_scope(self.database_url) as s:
            row = s.execute(
                select(UserSetting).where(UserSetting.user_id == user_id, UserSetting.key == key)
            ).scalars().first()
            if row is None:
                s.add(UserSetting(user_id=user_id, key=key, value=value))
            else:
                row.value = value

    # ----------------------------------------------------------------- audit
    def log_event(self, run_id: str, event: str, detail: dict | None = None) -> None:
        with session_scope(self.database_url) as s:
            s.add(AuditEvent(run_id=run_id, event=event, detail=detail or {}))

    def list_events(self, run_id: str) -> list[dict[str, Any]]:
        with session_scope(self.database_url) as s:
            rows = s.execute(
                select(AuditEvent).where(AuditEvent.run_id == run_id).order_by(AuditEvent.id)
            ).scalars()
            return [
                {"event": r.event, "detail": r.detail, "at": r.created_at.isoformat() if r.created_at else None}
                for r in rows
            ]
