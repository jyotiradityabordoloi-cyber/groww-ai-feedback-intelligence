"""The bundled showcase run: export one real run to a file, and load it into an empty database.

Used by the public read-only showcase (DEMO_MODE): the hosted app starts with a fresh database, so the run
shown to visitors comes from `demo/showcase_run.json.gz`. Only the run, its reviews, themes, approval request
and audit events are copied; Notion/Gmail action rows and user settings never are.
"""
from __future__ import annotations

import gzip
import json
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from config.settings import PROJECT_ROOT
from src.database.db import session_scope
from src.database.models import Approval, AuditEvent, ReviewRecord, Run, ThemeRecord

SHOWCASE_FILE = PROJECT_ROOT / "demo" / "showcase_run.json.gz"
_TABLES = (Run, ReviewRecord, ThemeRecord, Approval, AuditEvent)
_SKIP = {"id"}  # autoincrement keys are reassigned on load


def _row(obj) -> dict:
    out = {}
    for col in obj.__table__.columns:
        if col.name in _SKIP:
            continue
        v = getattr(obj, col.name)
        out[col.name] = v.isoformat() if isinstance(v, datetime) else v
    return out


def export_run(run_id: str, path: Path = SHOWCASE_FILE, database_url: str | None = None) -> Path:
    data: dict[str, list[dict]] = {}
    with session_scope(database_url) as s:
        for model in _TABLES:
            rows = s.scalars(select(model).where(model.run_id == run_id)).all()
            if model is Approval:  # only the latest version, still awaiting a decision
                rows = sorted(rows, key=lambda r: r.version)[-1:]
            data[model.__tablename__] = [_row(r) for r in rows]
    if not data["runs"]:
        raise ValueError(f"Run {run_id} not found")
    for a in data["approvals"]:
        a.update(status="pending", decided_at=None, decided_by=None, note=None)
        a["content"]["email"]["to"] = ""
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    return path


def _value(model, name: str, v):
    col = model.__table__.columns[name]
    if v is not None and col.type.python_type is datetime:
        return datetime.fromisoformat(v)
    return v


def load_showcase_if_empty(database_url: str | None = None, path: Path = SHOWCASE_FILE) -> bool:
    """Load the bundled run when the database has no runs. Returns True when it loaded one."""
    if not path.exists():
        return False
    with session_scope(database_url) as s:
        if s.scalar(select(Run.run_id).limit(1)) is not None:
            return False
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            data = json.load(fh)
        for model in _TABLES:  # parents first: runs before the rows that reference them
            s.add_all(model(**{k: _value(model, k, v) for k, v in row.items()})
                      for row in data.get(model.__tablename__, []))
            s.flush()  # no ORM relationships, so the flush order must be forced table by table
    return True


if __name__ == "__main__":  # pragma: no cover - maintainer helper
    import argparse

    parser = argparse.ArgumentParser(description="Export a run as the bundled showcase run.")
    parser.add_argument("run_id")
    print(export_run(parser.parse_args().run_id))
