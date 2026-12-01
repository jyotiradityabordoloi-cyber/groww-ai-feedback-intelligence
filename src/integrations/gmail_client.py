"""Gmail draft creation. Scope: gmail.compose only. This module never sends mail.

There is intentionally no send function. Drafts are tagged with an
`X-Pulse-Run-Id` header so a retry after an interrupted call can find an
already-created draft instead of making a second one.
"""
from __future__ import annotations

import base64
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from src.utils.logging import get_logger

log = get_logger(__name__)

SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]
RUN_ID_HEADER = "X-Pulse-Run-Id"


class GmailError(RuntimeError):
    pass


def load_credentials(credentials_file: Path, token_file: Path, allow_browser_flow: bool = False):
    """Load OAuth user credentials; refresh if expired. The browser consent flow runs only when allowed."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = None
    if token_file.exists():
        creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
        if creds and set(creds.scopes or []) - set(SCOPES):
            raise GmailError("Stored Gmail token has broader scopes than gmail.compose; delete token.json and re-authorise.")
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_file.write_text(creds.to_json(), encoding="utf-8")
    if not creds or not creds.valid:
        if not allow_browser_flow:
            raise GmailError("Gmail is not authorised. Run `python -m src.integrations.gmail_client --authorize`.")
        if not credentials_file.exists():
            raise GmailError(f"OAuth client file {credentials_file.name} not found.")
        from google_auth_oauthlib.flow import InstalledAppFlow

        flow = InstalledAppFlow.from_client_secrets_file(str(credentials_file), SCOPES)
        creds = flow.run_local_server(port=0)
        token_file.write_text(creds.to_json(), encoding="utf-8")
    return creds


def build_message(subject: str, body: str, to: str = "", run_id: str = "") -> dict[str, str]:
    msg = EmailMessage()
    if to:
        msg["To"] = to
    msg["Subject"] = subject
    if run_id:
        msg[RUN_ID_HEADER] = run_id
    msg.set_content(body)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    return {"raw": raw}


class GmailDraftClient:
    def __init__(self, credentials_file: Path | None = None, token_file: Path | None = None, service: Any = None):
        if service is None:
            from googleapiclient.discovery import build

            creds = load_credentials(credentials_file, token_file)
            service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        self.service = service

    def find_draft_by_run_id(self, run_id: str, scan: int = 25) -> dict[str, Any] | None:
        drafts = self.service.users().drafts().list(userId="me", maxResults=scan).execute().get("drafts", [])
        for d in drafts:
            full = self.service.users().drafts().get(userId="me", id=d["id"], format="metadata").execute()
            headers = full.get("message", {}).get("payload", {}).get("headers", [])
            if any(h.get("name", "").lower() == RUN_ID_HEADER.lower() and h.get("value") == run_id for h in headers):
                return full
        return None

    def get_draft_status(self, draft_id: str) -> dict[str, Any]:
        d = self.service.users().drafts().get(userId="me", id=draft_id, format="minimal").execute()
        labels = d.get("message", {}).get("labelIds", [])
        return {"draft_id": d["id"], "labels": labels, "is_draft": "DRAFT" in labels, "sent": "SENT" in labels}

    def create_draft(self, subject: str, body: str, to: str = "", run_id: str = "",
                     check_existing: bool = False) -> dict[str, Any]:
        if not subject or not body:
            raise GmailError("Subject and body are required.")
        if check_existing and run_id:
            found = self.find_draft_by_run_id(run_id)
            if found:
                return {"draft_id": found["id"], "message_id": found.get("message", {}).get("id"),
                        "status": "draft_exists", "created": False}
        draft = self.service.users().drafts().create(
            userId="me", body={"message": build_message(subject, body, to, run_id)}
        ).execute()
        return {"draft_id": draft["id"], "message_id": draft.get("message", {}).get("id"),
                "status": "draft_created_unsent", "created": True}


if __name__ == "__main__":  # pragma: no cover - interactive OAuth helper
    import argparse

    from config.settings import get_settings

    parser = argparse.ArgumentParser(description="Authorise Gmail draft access (gmail.compose scope).")
    parser.add_argument("--authorize", action="store_true")
    args = parser.parse_args()
    if args.authorize:
        s = get_settings()
        load_credentials(s.gmail_credentials_file, s.gmail_token_file, allow_browser_flow=True)
        print(f"Saved token to {s.gmail_token_file.name}. Scope: {SCOPES[0]}")
