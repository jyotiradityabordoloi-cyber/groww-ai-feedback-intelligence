"""Configuration / connection status for the UI. Never returns secret values."""
from __future__ import annotations

from typing import Any

from config.settings import Settings


def integration_status(settings: Settings, live: bool = False) -> dict[str, dict[str, Any]]:
    """`live=True` performs read-only calls (Notion database retrieve, Groq model list)."""
    out: dict[str, dict[str, Any]] = {}

    groq = {"configured": settings.groq_configured, "model": settings.groq_model, "detail": ""}
    if live and settings.groq_configured:
        try:
            from groq import Groq

            models = Groq(api_key=settings.groq_api_key, timeout=15).models.list()
            ids = {m.id for m in models.data}
            groq["connected"] = True
            groq["detail"] = "model available" if settings.groq_model in ids else "model not listed for this key"
        except Exception as exc:
            groq["connected"] = False
            groq["detail"] = f"{type(exc).__name__}: {exc}"[:200]
    out["groq"] = groq

    notion = {"configured": settings.notion_configured, "detail": ""}
    if live and settings.notion_configured:
        try:
            from src.integrations.notion_client import NotionWriter

            info = NotionWriter(settings.notion_api_key, settings.notion_database_id).check_access()
            notion["connected"] = info["ok"]
            notion["detail"] = (f"database '{info['database_title']}'"
                                + (f"; missing/mismatched: {info['missing_or_mismatched']}" if info["missing_or_mismatched"] else ""))
        except Exception as exc:
            notion["connected"] = False
            notion["detail"] = str(exc)[:200]
    out["notion"] = notion

    gmail = {
        "configured": settings.gmail_credentials_file.exists(),
        "authorised": settings.gmail_token_file.exists(),
        "scope": "gmail.compose (drafts only)",
        "detail": "" if settings.gmail_token_file.exists() else "run `python -m src.integrations.gmail_client --authorize`",
    }
    if live and gmail["authorised"]:
        try:
            from src.integrations.gmail_client import load_credentials

            creds = load_credentials(settings.gmail_credentials_file, settings.gmail_token_file)
            gmail["connected"] = bool(creds and creds.valid)
        except Exception as exc:
            gmail["connected"] = False
            gmail["detail"] = str(exc)[:200]
    out["gmail"] = gmail
    out["mcp"] = {"configured": True, "transport": settings.mcp_transport,
                  "tools": ["append_weekly_pulse_to_notion", "create_gmail_draft"]}
    return out
