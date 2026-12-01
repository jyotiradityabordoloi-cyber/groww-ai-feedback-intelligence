"""Append-only audit trail: SQLite `audit_events` plus a JSONL file in data/exports/."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.database.run_repository import RunRepository
from src.utils.dates import iso_now


class AuditLogger:
    def __init__(self, repo: RunRepository, jsonl_path: Path | None = None):
        self.repo = repo
        self.jsonl_path = jsonl_path

    def log(self, run_id: str, event: str, **detail: Any) -> None:
        self.repo.log_event(run_id, event, detail)
        if self.jsonl_path is not None:
            self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
            with self.jsonl_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"at": iso_now(), "run_id": run_id, "event": event, **detail},
                                    ensure_ascii=False, default=str) + "\n")

    def events(self, run_id: str) -> list[dict[str, Any]]:
        return self.repo.list_events(run_id)
