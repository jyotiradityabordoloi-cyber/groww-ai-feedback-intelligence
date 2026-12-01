"""Execute approved actions by calling the MCP tools.

Transport `stdio` spawns the MCP server (`python -m src.mcp_server.server`) and
calls its tools over MCP; `inprocess` calls the same tool implementation
directly (used by tests with mocked Notion/Gmail clients). Each integration is
attempted independently and its result recorded separately; a succeeded
action is never repeated.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from typing import Any

from config import constants as C
from config.settings import PROJECT_ROOT, Settings
from src.approval.approval_manager import ApprovalError, ApprovalManager
from src.database.run_repository import RunRepository
from src.utils.logging import get_logger

log = get_logger(__name__)


async def _call_stdio(tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=sys.executable, args=["-m", "src.mcp_server.server"],
                                   cwd=str(PROJECT_ROOT), env=dict(os.environ))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool, arguments)
    return parse_tool_result(result)


def parse_tool_result(result: Any) -> dict[str, Any]:
    is_error = getattr(result, "is_error", None)
    if is_error is None:
        is_error = getattr(result, "isError", False)
    structured = getattr(result, "structured_content", None) or getattr(result, "structuredContent", None)
    texts = [getattr(c, "text", "") for c in (getattr(result, "content", None) or [])]
    if is_error:
        return {"ok": False, "error": " ".join(texts) or "tool error"}
    if isinstance(structured, dict):
        data = structured.get("result", structured) if set(structured) == {"result"} else structured
        return {"ok": True, "data": data}
    for t in texts:
        try:
            return {"ok": True, "data": json.loads(t)}
        except (TypeError, ValueError):
            continue
    return {"ok": True, "data": {"raw": " ".join(texts)}}


class ActionExecutor:
    def __init__(self, settings: Settings, repo: RunRepository, approvals: ApprovalManager,
                 service: Any | None = None):
        self.settings = settings
        self.repo = repo
        self.approvals = approvals
        self.service = service  # WriteToolService for in-process transport

    def _call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if self.settings.mcp_transport == "inprocess" or self.service is not None:
            from src.mcp_server.server import ToolError, WriteToolService

            svc = self.service or WriteToolService(self.settings, self.repo)
            try:
                return {"ok": True, "data": getattr(svc, tool)(**arguments)}
            except ToolError as exc:
                return {"ok": False, "error": str(exc)}
        return asyncio.run(_call_stdio(tool, arguments))

    def execute(self, run_id: str, only: tuple[str, ...] = (C.ACTION_NOTION, C.ACTION_GMAIL)) -> dict[str, Any]:
        """Run every approved, not-yet-succeeded action. Raises ApprovalError if not approved."""
        approval = self.approvals.assert_approved(run_id)
        content, h = approval["content"], approval["content_hash"]
        results: dict[str, Any] = {}
        for action in only:
            prior = self.repo.get_action(run_id, action)
            if prior and prior["status"] == C.ACTION_SUCCEEDED:
                results[action] = {"ok": True, "skipped": "already succeeded", "data": prior}
                continue
            if action == C.ACTION_NOTION:
                args = {"run_id": run_id, "report": content["notion_payload"], "content_hash": h}
                tool = "append_weekly_pulse_to_notion"
            else:
                e = content["email"]
                args = {"run_id": run_id, "subject": e["subject"], "body": e["body"], "to": e["to"], "content_hash": h}
                tool = "create_gmail_draft"
            try:
                results[action] = self._call(tool, args)
            except Exception as exc:  # transport failure (e.g. server could not start)
                log.exception("MCP call %s failed", tool)
                results[action] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
                if not (self.repo.get_action(run_id, action) or {}).get("status") == C.ACTION_SUCCEEDED:
                    self.repo.begin_action(run_id, action, h)
                    self.repo.finish_action(run_id, action, status=C.ACTION_FAILED, error=results[action]["error"])
        actions = self.repo.list_actions(run_id)
        done = all(actions.get(a, {}).get("status") == C.ACTION_SUCCEEDED for a in (C.ACTION_NOTION, C.ACTION_GMAIL))
        self.repo.update_run_status(run_id, "completed" if done else "partially_completed")
        return {"results": results, "actions": actions, "all_succeeded": done}


__all__ = ["ActionExecutor", "ApprovalError", "parse_tool_result"]
