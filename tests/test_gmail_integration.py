"""Gmail integration against a mocked Gmail service (clearly labelled mock; nothing is sent)."""
import base64
import email
import email.policy

from config import constants as C
from src.integrations import gmail_client
from src.integrations.gmail_client import RUN_ID_HEADER, SCOPES, GmailDraftClient


def test_scope_is_compose_only():
    assert SCOPES == ["https://www.googleapis.com/auth/gmail.compose"]


def test_module_has_no_send_function():
    assert not [n for n in dir(gmail_client) if "send" in n.lower()]
    assert not [n for n in dir(GmailDraftClient) if "send" in n.lower()]


def test_approved_run_creates_unsent_draft(env):
    env.approve_latest()
    out = env.executor().execute(env.state["run_id"])
    assert out["actions"][C.ACTION_GMAIL]["status"] == C.ACTION_SUCCEEDED
    assert len(env.gmail.drafts_created) == 1
    assert env.gmail.send_calls == []
    raw = env.gmail.drafts_created[0]["body"]["message"]["raw"]
    msg = email.message_from_bytes(base64.urlsafe_b64decode(raw), policy=email.policy.default)
    assert msg["Subject"] == f"Weekly Product Pulse + Customer Clarification — {env.state['run_date']}"
    assert msg["To"] == "team@example.com"
    assert msg[RUN_ID_HEADER] == env.state["run_id"]
    body = msg.get_content()
    assert "Section 1: Weekly Product Pulse" in body and "Section 2: Fee Explanation" in body
    assert "CUSTOMER SUPPORT FEE EXPLANATION" in body


def test_retry_after_interrupted_call_finds_existing_draft(env):
    env.approve_latest()
    rid = env.state["run_id"]
    latest = env.approvals.current(rid)
    e = latest["content"]["email"]
    # Simulate: draft was created but the process died before recording success.
    GmailDraftClient(service=env.gmail).create_draft(e["subject"], e["body"], e["to"], run_id=rid)
    env.repo.begin_action(rid, C.ACTION_GMAIL, latest["content_hash"])
    res = env.service.create_gmail_draft(rid, e["subject"], e["body"], e["to"], latest["content_hash"])
    assert res["status"] == "draft_exists" and len(env.gmail.drafts_created) == 1


def test_mcp_server_exposes_only_two_tools_and_no_send(settings, repo):
    import asyncio

    from src.mcp_server.server import WriteToolService, build_server

    server = build_server(WriteToolService(settings, repo))
    tools = asyncio.run(server.list_tools())
    names = sorted(t.name for t in tools)
    assert names == ["append_weekly_pulse_to_notion", "create_gmail_draft"]
    assert not any("send" in n for n in names)
