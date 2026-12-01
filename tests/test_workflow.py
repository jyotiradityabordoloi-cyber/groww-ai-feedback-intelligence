import asyncio
import os
import sys

import pytest

from config import constants as C
from config.settings import PROJECT_ROOT
from src.workflow.graph import build_analysis_graph, execute_approved
from tests.conftest import Env, make_reviews


def test_full_analysis_produces_traceable_reports(env):
    s = env.state
    assert s["run_status"] == "awaiting_approval"
    assert 1 <= len(s["themes"]) <= C.MAX_THEMES and len(s["top_themes"]) == min(3, len(s["themes"]))
    assert len(s["quotes"]) == 3
    assert s["fee_issue"]["status"] == "identified" and s["fee_issue"]["fee_category"] == "dp_charges"
    assert s["fee_explanation"]["status"] == "complete"
    assert len(s["fee_explanation"]["sources"]) == 2
    assert s["weekly_pulse"]["word_count"] <= C.PULSE_MAX_WORDS
    assert s["validation_results"]["passed"]
    assert env.repo.get_run(s["run_id"])["run_id"] == s["run_id"]


def test_no_fee_issue_path_skips_retrieval_and_flags_insufficient_evidence(settings, repo):
    e = Env(settings, repo, records=make_reviews(per_topic=8, topics=("withdrawal", "crash", "easy")))
    s = e.analyse()
    assert s["fee_issue"]["status"] == C.INSUFFICIENT_EVIDENCE
    assert s["fee_explanation"]["status"] == "not_generated_insufficient_evidence"
    assert e.http.calls == []  # no documentation retrieval was attempted
    assert s["validation_results"]["passed"]
    payload = e.approvals.current(s["run_id"])["content"]["notion_payload"]
    assert payload["identified_fee_issue"]["status"] == C.INSUFFICIENT_EVIDENCE
    assert payload["source_links"] == []


def test_too_few_reviews_graceful(settings, repo):
    e = Env(settings, repo, records=make_reviews(per_topic=1))
    s = e.analyse()
    assert s["run_status"] == "awaiting_approval"
    assert s["themes"] == [] and s["weekly_pulse"]["status"] == C.INSUFFICIENT_EVIDENCE
    assert s["quotes_result"]["status"] == C.INSUFFICIENT_EVIDENCE


def test_all_invalid_rows_fail_cleanly(settings, repo):
    e = Env(settings, repo, records=[{"review_id": "x", "review_text": "", "rating": 9, "review_date": "bad"}])
    s = e.analyse()
    assert s["run_status"] == "failed" and "No valid reviews" in s["error"]
    assert e.approvals.current(s["run_id"]) is None


def test_analysis_graph_has_no_write_node(env):
    nodes = set(build_analysis_graph(env.deps).get_graph().nodes)
    assert "execute_approved_actions" not in nodes
    assert "prepare_approval" in nodes


def test_execution_graph_blocks_without_approval_then_writes_once(env):
    rid = env.state["run_id"]
    blocked = execute_approved(env.deps, rid)
    assert "blocked" in blocked["execution"]
    assert env.notion.created == [] and env.gmail.drafts_created == []
    env.approve_latest()
    done = execute_approved(env.deps, rid)
    assert done["notion_status"] == C.ACTION_SUCCEEDED and done["gmail_status"] == C.ACTION_SUCCEEDED
    assert len(env.notion.created) == 1 and len(env.gmail.drafts_created) == 1
    assert env.gmail.send_calls == []
    events = [e["event"] for e in env.repo.list_events(rid)]
    for ev in ("approval_requested", "approved", "notion_succeeded", "gmail_draft_created"):
        assert ev in events


def test_mcp_stdio_server_lists_tools_and_refuses_unapproved(env, monkeypatch):
    """Real MCP over stdio: spawn the server process and call a tool without approval."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    rid = env.state["run_id"]
    pending = env.approvals.current(rid)
    environ = dict(os.environ, DATABASE_URL=env.settings.database_url, DATA_DIR=str(env.settings.data_dir),
                   NOTION_API_KEY="", NOTION_DATABASE_ID="")

    async def go():
        params = StdioServerParameters(command=sys.executable, args=["-m", "src.mcp_server.server"],
                                       cwd=str(PROJECT_ROOT), env=environ)
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as session:
                await session.initialize()
                tools = await session.list_tools()
                result = await session.call_tool("append_weekly_pulse_to_notion", {
                    "run_id": rid, "report": pending["content"]["notion_payload"],
                    "content_hash": pending["content_hash"]})
                return sorted(t.name for t in tools.tools), result

    names, result = asyncio.run(go())
    assert names == ["append_weekly_pulse_to_notion", "create_gmail_draft"]
    assert result.is_error
    assert "Refused" in " ".join(getattr(c, "text", "") for c in result.content)
    assert env.notion.created == []
