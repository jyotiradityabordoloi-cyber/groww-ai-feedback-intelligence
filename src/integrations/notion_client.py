"""Notion writer: one new database entry per run, never overwriting.

Uses the Notion API version 2022-06-28 (database-parented pages) so it works
with a standard single-source database. The page and its report blocks are
created in a single `pages.create` call, so a page that exists is complete.
Duplicate protection: the database is queried for the run's Run ID before any
create.
"""
from __future__ import annotations

import json
from typing import Any

from config.constants import NOTION_DATABASE_NAME
from src.utils.logging import get_logger

log = get_logger(__name__)

NOTION_API_VERSION = "2022-06-28"
RICH_TEXT_LIMIT = 1900

EXPECTED_PROPERTIES = {
    "Run Date": "date",
    "Reviews Analyzed": "number",
    "Top Themes": "rich_text",
    "Identified Fee Issue": "rich_text",
    "Approval Status": "select",
    "Notion Write Status": "select",
    "Gmail Draft Status": "select",
    "Run ID": "rich_text",
}


class NotionError(RuntimeError):
    pass


def _rt(text: str) -> list[dict[str, Any]]:
    text = text or ""
    chunks = [text[i: i + RICH_TEXT_LIMIT] for i in range(0, len(text), RICH_TEXT_LIMIT)] or [""]
    return [{"type": "text", "text": {"content": c}} for c in chunks]


def _heading(text: str, level: int = 2) -> dict[str, Any]:
    key = f"heading_{level}"
    return {"object": "block", "type": key, key: {"rich_text": _rt(text)}}


def _para(text: str) -> dict[str, Any]:
    return {"object": "block", "type": "paragraph", "paragraph": {"rich_text": _rt(text)}}


def _bullet(text: str) -> dict[str, Any]:
    return {"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": _rt(text)}}


def _code(text: str, language: str = "json") -> dict[str, Any]:
    return {"object": "block", "type": "code", "code": {"rich_text": _rt(text), "language": language}}


def build_report_blocks(payload: dict[str, Any]) -> list[dict[str, Any]]:
    fee = payload.get("identified_fee_issue") or {}
    blocks: list[dict[str, Any]] = []

    blocks.append(_heading("1. Executive Summary"))
    blocks += [_para(p) for p in payload["weekly_pulse"].split("\n\n") if p.strip()]

    blocks.append(_heading("2. Top Three Customer Themes"))
    for t in payload.get("top_theme_details", []):
        blocks.append(_bullet(f"{t['name']} — {t['review_count']} reviews ({t['percentage']}%), "
                              f"analytical priority score {t.get('priority_score')}. "
                              f"Representative review IDs: {', '.join(t['representative_review_ids'])}"))

    blocks.append(_heading("3. Customer Quotations"))
    if payload.get("quotes"):
        for q in payload["quotes"]:
            blocks.append({"object": "block", "type": "quote",
                           "quote": {"rich_text": _rt(f"{q['quote']}\n— ★{q['rating']}, {q['review_date']}, "
                                                      f"review ID {q['review_id']}")}})
    else:
        blocks.append(_para("Insufficient eligible verbatim quotes in this period."))

    blocks.append(_heading("4. Identified Fee Misunderstanding"))
    if fee.get("status") == "identified":
        blocks.append(_para(f"{fee['fee_name']}: {fee['confusion_description']}"))
        blocks.append(_para(f"Evidence: {fee['evidence_count']} reviews (confidence {fee['confidence']}). "
                            f"Review IDs: {', '.join(fee['supporting_review_ids'])}"))
    else:
        blocks.append(_para(f"Insufficient evidence. {fee.get('detail') or ''}"))

    blocks.append(_heading("5. Fee Explanation"))
    if payload.get("explanation_bullets"):
        if payload.get("fee_explanation_heading"):
            blocks.append(_para(payload["fee_explanation_heading"]))
        blocks += [_bullet(b) for b in payload["explanation_bullets"]]
        blocks.append(_para(f"Last checked: {payload.get('last_checked')}"))
    else:
        blocks.append(_para(payload.get("fee_explanation_text") or "Not generated."))

    blocks.append(_heading("6. Official Sources"))
    if payload.get("source_links"):
        for url in payload["source_links"]:
            blocks.append({"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {
                "rich_text": [{"type": "text", "text": {"content": url, "link": {"url": url}}}]}})
    else:
        blocks.append(_para("No verified official sources attached."))

    blocks.append(_heading("7. Dataset Information"))
    ds = payload.get("dataset", {})
    period = payload.get("analysis_period", {})
    blocks.append(_para(f"Source: {ds.get('source')} | Period: {period.get('start')} – {period.get('end')} | "
                        f"Total: {ds.get('total_reviews')} | Valid: {ds.get('valid_reviews')} | "
                        f"Analysed: {ds.get('analyzed_reviews')} | Sentiment: {ds.get('sentiment')}"))

    blocks.append(_heading("8. Run Metadata"))
    blocks.append(_para(f"Run ID: {payload['run_id']} | {json.dumps(payload.get('run_metadata', {}))}"))
    structured = {k: payload.get(k) for k in ("date", "top_themes", "weekly_pulse", "identified_fee_issue",
                                              "explanation_bullets", "source_links")}
    blocks.append(_code(json.dumps(structured, ensure_ascii=False, indent=2)))
    return blocks


def parse_notion_id(value: str) -> str:
    """Accept a Notion page/database URL or ID and return the 32-hex ID with dashes."""
    import re

    m = re.findall(r"[0-9a-fA-F]{32}|[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}", value or "")
    if not m:
        raise NotionError("Could not find a Notion page ID in the value given (expected a page URL or 32-character ID).")
    h = m[-1].replace("-", "").lower()
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"


SELECT_OPTIONS = {
    "Approval Status": ["Pending", "Approved", "Rejected"],
    "Notion Write Status": ["Succeeded", "Failed"],
    "Gmail Draft Status": ["Pending", "Draft created", "Failed"],
}


def create_pulse_database(api_key: str, parent_page_id: str, client: Any | None = None) -> dict[str, Any]:
    """Create the 'Groww Weekly Product Pulse' database (exact schema) inside a page the integration can access."""
    if client is None:
        from notion_client import Client

        client = Client(auth=api_key, notion_version=NOTION_API_VERSION)
    props: dict[str, Any] = {"Title": {"title": {}}}
    for name, typ in EXPECTED_PROPERTIES.items():
        if typ == "select":
            props[name] = {"select": {"options": [{"name": o} for o in SELECT_OPTIONS.get(name, [])]}}
        else:
            props[name] = {typ: {}}
    try:
        db = client.request(path="databases", method="POST", body={
            "parent": {"type": "page_id", "page_id": parse_notion_id(parent_page_id)},
            "title": [{"type": "text", "text": {"content": NOTION_DATABASE_NAME}}],
            "properties": props,
        })
    except NotionError:
        raise
    except Exception as exc:
        raise NotionError(
            f"Notion refused to create the database: {exc}. Check that the parent page is shared with "
            "your integration (page ••• menu → Connections)."
        ) from exc
    return {"database_id": db["id"], "url": db.get("url")}


class NotionWriter:
    def __init__(self, api_key: str, database_id: str, client: Any | None = None):
        if not (api_key and database_id) and client is None:
            raise NotionError("Notion is not configured (NOTION_API_KEY / NOTION_DATABASE_ID).")
        self.database_id = database_id
        if client is None:
            from notion_client import Client

            client = Client(auth=api_key, notion_version=NOTION_API_VERSION)
        self.client = client
        self._title_prop: str | None = None
        self._props: dict[str, str] = {}

    # --------------------------------------------------------------- schema
    def check_access(self) -> dict[str, Any]:
        """Retrieve the database and compare its properties with the expected schema."""
        try:
            db = self.client.request(path=f"databases/{self.database_id}", method="GET")
        except Exception as exc:
            raise NotionError(f"Cannot access the Notion database: {exc}") from exc
        props = {name: spec.get("type") for name, spec in (db.get("properties") or {}).items()}
        self._props = props
        self._title_prop = next((n for n, t in props.items() if t == "title"), None)
        missing = [n for n, t in EXPECTED_PROPERTIES.items() if props.get(n) != t]
        title = "".join(t.get("plain_text", "") for t in db.get("title", []))
        return {"ok": self._title_prop is not None and "Run ID" not in missing,
                "database_title": title, "title_property": self._title_prop,
                "missing_or_mismatched": missing, "expected_name": NOTION_DATABASE_NAME}

    def _ensure_schema(self) -> None:
        if self._title_prop is None:
            info = self.check_access()
            if not info["ok"]:
                raise NotionError(
                    "Database schema is not usable: needs a title property and a 'Run ID' rich text property. "
                    f"Missing/mismatched: {info['missing_or_mismatched']}"
                )

    # -------------------------------------------------------------- queries
    def find_page_by_run_id(self, run_id: str) -> dict[str, Any] | None:
        self._ensure_schema()
        res = self.client.request(
            path=f"databases/{self.database_id}/query", method="POST",
            body={"filter": {"property": "Run ID", "rich_text": {"equals": run_id}}, "page_size": 5},
        )
        results = res.get("results", [])
        return results[0] if results else None

    # --------------------------------------------------------------- writes
    def _properties(self, payload: dict[str, Any], approval_status: str) -> dict[str, Any]:
        fee = payload.get("identified_fee_issue") or {}
        fee_text = (f"{fee.get('fee_name')} ({fee.get('evidence_count')} reviews)"
                    if fee.get("status") == "identified" else "Insufficient evidence")
        values: dict[str, Any] = {
            self._title_prop: {"title": _rt(f"Weekly Product Pulse — {payload['date']}")},
            "Run Date": {"date": {"start": payload["date"]}},
            "Reviews Analyzed": {"number": payload.get("reviews_analyzed", 0)},
            "Top Themes": {"rich_text": _rt(", ".join(payload.get("top_themes", [])))},
            "Identified Fee Issue": {"rich_text": _rt(fee_text)},
            "Approval Status": {"select": {"name": approval_status}},
            "Notion Write Status": {"select": {"name": "Succeeded"}},
            "Gmail Draft Status": {"select": {"name": "Pending"}},
            "Run ID": {"rich_text": _rt(payload["run_id"])},
        }
        # Only send properties that exist with the right type; the title is always present.
        return {k: v for k, v in values.items()
                if k == self._title_prop or self._props.get(k) == EXPECTED_PROPERTIES.get(k)}

    def create_weekly_entry(self, payload: dict[str, Any], approval_status: str = "Approved") -> dict[str, Any]:
        for key in ("run_id", "date", "weekly_pulse"):
            if not payload.get(key):
                raise NotionError(f"Payload is missing required field '{key}'.")
        existing = self.find_page_by_run_id(payload["run_id"])
        if existing:
            log.info("Notion entry for run %s already exists; not creating a duplicate.", payload["run_id"])
            return {"page_id": existing["id"], "url": existing.get("url"), "created": False}
        blocks = build_report_blocks(payload)
        page = self.client.pages.create(
            parent={"database_id": self.database_id},
            properties=self._properties(payload, approval_status),
            children=blocks[:100],
        )
        for i in range(100, len(blocks), 100):
            self.client.blocks.children.append(block_id=page["id"], children=blocks[i: i + 100])
        return {"page_id": page["id"], "url": page.get("url"), "created": True}

    def set_gmail_status(self, page_id: str, status: str) -> None:
        if self._props.get("Gmail Draft Status") == "select":
            self.client.pages.update(page_id=page_id, properties={"Gmail Draft Status": {"select": {"name": status}}})


def _set_env_value(env_path, key: str, value: str) -> None:
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    for i, line in enumerate(lines):
        if line.split("=", 1)[0].strip() == key:
            lines[i] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":  # pragma: no cover - interactive helper
    import argparse
    import sys

    from config.settings import PROJECT_ROOT, get_settings

    p = argparse.ArgumentParser(description="Notion setup helper")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--create-database", metavar="PARENT_PAGE_URL",
                   help="Create the 'Groww Weekly Product Pulse' database inside this page and save its ID to .env")
    g.add_argument("--check", action="store_true", help="Read-only check of NOTION_DATABASE_ID access and schema")
    args = p.parse_args()
    s = get_settings()
    if not s.notion_api_key:
        sys.exit("NOTION_API_KEY is not set in .env")
    try:
        if args.create_database:
            out = create_pulse_database(s.notion_api_key, args.create_database)
            _set_env_value(PROJECT_ROOT / ".env", "NOTION_DATABASE_ID", out["database_id"])
            print(f"Created database {out['database_id']} and saved NOTION_DATABASE_ID to .env\n{out.get('url') or ''}")
        else:
            if not s.notion_database_id:
                sys.exit("NOTION_DATABASE_ID is not set in .env")
            info = NotionWriter(s.notion_api_key, s.notion_database_id).check_access()
            print(json.dumps(info, indent=2))
            sys.exit(0 if info["ok"] and not info["missing_or_mismatched"] else 1)
    except NotionError as exc:
        sys.exit(f"Error: {exc}")
