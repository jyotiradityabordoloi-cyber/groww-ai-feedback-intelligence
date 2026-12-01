"""MCP server exposing exactly two narrowly scoped write tools.

    append_weekly_pulse_to_notion  -> new Notion database entry (never overwrites)
    create_gmail_draft             -> unsent Gmail draft (there is NO send tool)

Each tool independently re-checks, against the SQLite approval record, that
the latest content version for the run is APPROVED and that the arguments are
byte-for-byte the approved content (by hash and deep equality). It also
refuses duplicate writes for a run that already succeeded. The UI cannot
bypass these checks by calling the tools directly.

Run standalone (stdio):  python -m src.mcp_server.server
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

if __package__ in (None, ""):  # allow `python src/mcp_server/server.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from config import constants as C
from config.settings import Settings, get_settings
from src.approval.approval_manager import ApprovalError, ApprovalManager
from src.approval.audit_logger import AuditLogger
from src.database.run_repository import RunRepository
from src.utils.logging import get_logger, setup_logging

log = get_logger(__name__)

TOOL_NAMES = ("append_weekly_pulse_to_notion", "create_gmail_draft")


try:  # MCP surfaces the message of its own ToolError to the client; other exceptions are masked.
    from mcp.server.mcpserver.exceptions import ToolError as _MCPToolError
except ImportError:  # pragma: no cover
    _MCPToolError = RuntimeError


class ToolError(_MCPToolError):
    pass


class WriteToolService:
    """Implementation shared by the MCP tools and the in-process transport (tests)."""

    def __init__(self, settings: Settings, repo: RunRepository | None = None,
                 notion_factory: Callable[[], Any] | None = None, gmail_factory: Callable[[], Any] | None = None):
        self.settings = settings
        self.repo = repo or RunRepository(settings.database_url)
        self.audit = AuditLogger(self.repo, settings.data_dir / "exports" / "audit_log.jsonl")
        self.approvals = ApprovalManager(self.repo, self.audit)
        self._notion_factory = notion_factory
        self._gmail_factory = gmail_factory

    def _notion(self):
        if self._notion_factory:
            return self._notion_factory()
        from src.integrations.notion_client import NotionWriter

        return NotionWriter(self.settings.notion_api_key, self.settings.notion_database_id)

    def _gmail(self):
        if self._gmail_factory:
            return self._gmail_factory()
        from src.integrations.gmail_client import GmailDraftClient

        return GmailDraftClient(self.settings.gmail_credentials_file, self.settings.gmail_token_file)

    def _approved_content(self, run_id: str, content_hash: str) -> dict[str, Any]:
        if not run_id or not isinstance(run_id, str):
            raise ToolError("run_id is required.")
        if not content_hash:
            raise ToolError("content_hash is required.")
        try:
            latest = self.approvals.assert_approved(run_id)
        except ApprovalError as exc:
            self.audit.log(run_id, "write_refused", reason=str(exc))
            raise ToolError(f"Refused: {exc}") from exc
        if latest["content_hash"] != content_hash:
            self.audit.log(run_id, "write_refused", reason="content hash does not match approved version")
            raise ToolError("Refused: content hash does not match the approved version.")
        return latest

    # ----------------------------------------------------------- Notion
    def append_weekly_pulse_to_notion(self, run_id: str, report: dict[str, Any], content_hash: str) -> dict[str, Any]:
        missing = [k for k in ("run_id", "date", "weekly_pulse", "top_themes") if not report or k not in report]
        if missing:
            raise ToolError(f"Report is missing required field(s): {', '.join(missing)}")
        if report["run_id"] != run_id:
            raise ToolError("report.run_id does not match run_id.")
        latest = self._approved_content(run_id, content_hash)
        if latest["content"]["notion_payload"] != report:
            self.audit.log(run_id, "write_refused", action=C.ACTION_NOTION, reason="report differs from approved")
            raise ToolError("Refused: report differs from the approved Notion payload.")

        prior = self.repo.get_action(run_id, C.ACTION_NOTION)
        if prior and prior["status"] == C.ACTION_SUCCEEDED:
            return {"status": "already_completed", "page_id": prior["external_id"], "url": prior["external_url"],
                    "created": False}
        self.repo.begin_action(run_id, C.ACTION_NOTION, content_hash)
        try:
            result = self._notion().create_weekly_entry(report, approval_status="Approved")
        except Exception as exc:
            self.repo.finish_action(run_id, C.ACTION_NOTION, status=C.ACTION_FAILED, error=str(exc)[:1000])
            self.audit.log(run_id, "notion_failed", error=str(exc)[:500])
            raise ToolError(f"Notion write failed: {exc}") from exc
        self.repo.finish_action(run_id, C.ACTION_NOTION, status=C.ACTION_SUCCEEDED,
                                external_id=result["page_id"], external_url=result.get("url"))
        self.audit.log(run_id, "notion_succeeded", page_id=result["page_id"], url=result.get("url"),
                       created=result.get("created"))
        return {"status": "created" if result.get("created") else "already_existed_in_notion", **result}

    # ------------------------------------------------------------ Gmail
    def create_gmail_draft(self, run_id: str, subject: str, body: str, to: str, content_hash: str) -> dict[str, Any]:
        if not subject or not body:
            raise ToolError("subject and body are required.")
        latest = self._approved_content(run_id, content_hash)
        if latest["content"]["email"] != {"to": to, "subject": subject, "body": body}:
            self.audit.log(run_id, "write_refused", action=C.ACTION_GMAIL, reason="email differs from approved")
            raise ToolError("Refused: email differs from the approved draft.")

        prior = self.repo.get_action(run_id, C.ACTION_GMAIL)
        if prior and prior["status"] == C.ACTION_SUCCEEDED:
            return {"status": "already_completed", "draft_id": prior["external_id"], "created": False}
        # A previous attempt that did not record an outcome may have created the draft: look for it first.
        check_existing = bool(prior and prior["status"] in (C.ACTION_IN_PROGRESS, C.ACTION_FAILED))
        self.repo.begin_action(run_id, C.ACTION_GMAIL, content_hash)
        try:
            result = self._gmail().create_draft(subject, body, to=to, run_id=run_id, check_existing=check_existing)
        except Exception as exc:
            self.repo.finish_action(run_id, C.ACTION_GMAIL, status=C.ACTION_FAILED, error=str(exc)[:1000])
            self.audit.log(run_id, "gmail_failed", error=str(exc)[:500])
            raise ToolError(f"Gmail draft creation failed: {exc}") from exc
        self.repo.finish_action(run_id, C.ACTION_GMAIL, status=C.ACTION_SUCCEEDED, external_id=result["draft_id"])
        self.audit.log(run_id, "gmail_draft_created", draft_id=result["draft_id"], created=result.get("created"),
                       sent=False)
        notion = self.repo.get_action(run_id, C.ACTION_NOTION)
        if notion and notion["status"] == C.ACTION_SUCCEEDED:
            try:  # best effort: reflect the draft status on the Notion entry
                writer = self._notion()
                writer.check_access()
                writer.set_gmail_status(notion["external_id"], "Draft created")
            except Exception as exc:
                log.warning("Could not update Gmail status on Notion page: %s", exc)
        return result


def build_server(service: WriteToolService | None = None):
    from mcp.server.mcpserver import MCPServer

    svc = service or WriteToolService(get_settings())
    server = MCPServer(
        name="groww-feedback-write-tools",
        instructions="Approval-gated write tools. Both refuse content that is not the approved version. "
                     "There is no tool that sends email.",
    )

    @server.tool(name="append_weekly_pulse_to_notion",
                 description="Create a NEW weekly entry in the Notion database for an APPROVED run and append "
                             "the report blocks. Refuses unapproved/changed content and duplicate run IDs.")
    def append_weekly_pulse_to_notion(run_id: str, report: dict[str, Any], content_hash: str) -> dict[str, Any]:
        return svc.append_weekly_pulse_to_notion(run_id, report, content_hash)

    @server.tool(name="create_gmail_draft",
                 description="Create an UNSENT Gmail draft with the APPROVED subject and body. Never sends.")
    def create_gmail_draft(run_id: str, subject: str, body: str, to: str, content_hash: str) -> dict[str, Any]:
        return svc.create_gmail_draft(run_id, subject, body, to, content_hash)

    return server


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    build_server(WriteToolService(settings)).run("stdio")


if __name__ == "__main__":
    main()
