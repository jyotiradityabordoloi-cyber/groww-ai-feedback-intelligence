import pytest

from config import constants as C
from src.approval.approval_manager import ApprovalError, content_hash


def _no_writes(env):
    assert env.notion.created == [] and env.gmail.drafts_created == []


def test_analysis_stops_at_approval_without_writes(env):
    assert env.state["run_status"] == "awaiting_approval"
    assert env.approvals.current(env.state["run_id"])["status"] == C.APPROVAL_PENDING
    _no_writes(env)


def test_no_approval_means_no_external_writes(env):
    with pytest.raises(ApprovalError):
        env.executor().execute(env.state["run_id"])
    _no_writes(env)


def test_rejected_report_executes_nothing(env):
    rid = env.state["run_id"]
    v = env.approvals.current(rid)
    env.approvals.reject(rid, v["version"], "not accurate")
    with pytest.raises(ApprovalError):
        env.executor().execute(rid)
    _no_writes(env)


def test_editing_after_approval_invalidates_it(env):
    rid = env.state["run_id"]
    env.approve_latest()
    approved = env.approvals.current(rid)
    env.approvals.edit(rid, pulse_text=approved["content"]["notion_payload"]["weekly_pulse"] + "\nExtra line.")
    latest = env.approvals.current(rid)
    assert latest["version"] == approved["version"] + 1 and latest["status"] == C.APPROVAL_PENDING
    history = env.repo.list_approvals(rid)
    assert history[0]["status"] == C.APPROVAL_SUPERSEDED
    with pytest.raises(ApprovalError):
        env.executor().execute(rid)
    _no_writes(env)


def test_stale_approval_of_old_version_rejected(env):
    rid = env.state["run_id"]
    old = env.approvals.current(rid)
    env.approvals.edit(rid, recipient="other@example.com")
    with pytest.raises(ApprovalError, match="Stale"):
        env.approvals.approve(rid, old["version"], old["content_hash"])


def test_approval_blocked_when_edit_breaks_limits(env):
    rid = env.state["run_id"]
    env.approvals.edit(rid, pulse_text="word " * 300)
    latest = env.approvals.current(rid)
    with pytest.raises(ApprovalError, match="250"):
        env.approvals.approve(rid, latest["version"], latest["content_hash"])


def test_approval_blocked_when_edited_bullet_adds_unsupported_amount(env):
    rid = env.state["run_id"]
    payload = env.approvals.current(rid)["content"]["notion_payload"]
    assert payload["fee_explanation_status"] == "complete"
    env.approvals.edit(rid, fee_bullets=payload["explanation_bullets"] + ["DP charges are only ₹1 per year."])
    latest = env.approvals.current(rid)
    with pytest.raises(ApprovalError, match="every number"):
        env.approvals.approve(rid, latest["version"], latest["content_hash"])


def test_mcp_tool_refuses_content_that_differs_from_approved(env):
    from src.mcp_server.server import ToolError

    rid = env.state["run_id"]
    env.approve_latest()
    approved = env.approvals.current(rid)
    tampered = dict(approved["content"]["notion_payload"], weekly_pulse="Something else")
    with pytest.raises(ToolError, match="differs"):
        env.service.append_weekly_pulse_to_notion(rid, tampered, approved["content_hash"])
    with pytest.raises(ToolError, match="hash"):
        env.service.append_weekly_pulse_to_notion(rid, approved["content"]["notion_payload"], "0" * 64)
    e = approved["content"]["email"]
    with pytest.raises(ToolError, match="differs"):
        env.service.create_gmail_draft(rid, e["subject"], e["body"] + " PS", e["to"], approved["content_hash"])
    _no_writes(env)


def test_mcp_tool_refuses_unapproved_run_even_if_called_directly(env):
    from src.mcp_server.server import ToolError

    rid = env.state["run_id"]
    pending = env.approvals.current(rid)
    with pytest.raises(ToolError, match="Refused"):
        env.service.append_weekly_pulse_to_notion(rid, pending["content"]["notion_payload"], pending["content_hash"])
    _no_writes(env)
    events = [e["event"] for e in env.repo.list_events(rid)]
    assert "write_refused" in events


def test_content_hash_is_deterministic(env):
    c = env.approvals.current(env.state["run_id"])["content"]
    assert content_hash(c) == content_hash(dict(reversed(list(c.items()))))
