"""Notion integration against a mocked Notion client (clearly labelled mock; no real writes)."""
from config import constants as C
from src.integrations.notion_client import NotionWriter, build_report_blocks
from tests.conftest import FakeNotion


def test_approved_run_creates_one_entry_with_all_sections(env):
    env.approve_latest()
    out = env.executor().execute(env.state["run_id"])
    assert out["all_succeeded"]
    assert len(env.notion.created) == 1
    page = env.notion.created[0]
    assert page["parent"] == {"database_id": "db_test"}
    assert page["properties"]["Run ID"]["rich_text"][0]["text"]["content"] == env.state["run_id"]
    assert page["properties"]["Approval Status"]["select"]["name"] == "Approved"
    headings = [b[b["type"]]["rich_text"][0]["text"]["content"] for b in page["children"] if b["type"] == "heading_2"]
    assert headings == ["1. Executive Summary", "2. Top Three Customer Themes", "3. Customer Quotations",
                        "4. Identified Fee Misunderstanding", "5. Fee Explanation", "6. Official Sources",
                        "7. Dataset Information", "8. Run Metadata"]
    action = env.repo.get_action(env.state["run_id"], C.ACTION_NOTION)
    assert action["status"] == C.ACTION_SUCCEEDED and action["external_id"] == page["id"]


def test_duplicate_run_retry_does_not_create_second_entry(env):
    env.approve_latest()
    ex = env.executor()
    ex.execute(env.state["run_id"])
    ex.execute(env.state["run_id"])
    # Direct tool call again (as a retrying MCP client would) is also a no-op.
    latest = env.approvals.current(env.state["run_id"])
    res = env.service.append_weekly_pulse_to_notion(env.state["run_id"], latest["content"]["notion_payload"],
                                                    latest["content_hash"])
    assert res["status"] == "already_completed"
    assert len(env.notion.created) == 1


def test_existing_notion_page_with_same_run_id_is_not_duplicated():
    fake = FakeNotion()
    w = NotionWriter("k", "db", client=fake)
    payload = {"run_id": "run_x", "date": "2026-11-30", "weekly_pulse": "p", "top_themes": [], "reviews_analyzed": 1}
    first = w.create_weekly_entry(payload)
    second = w.create_weekly_entry(payload)
    assert first["created"] and not second["created"] and first["page_id"] == second["page_id"]
    assert len(fake.created) == 1


def test_schema_check_reports_missing_properties():
    fake = FakeNotion()
    del fake.properties["Run ID"]
    info = NotionWriter("k", "db", client=fake).check_access()
    assert not info["ok"] and "Run ID" in info["missing_or_mismatched"]


def test_notion_succeeds_gmail_fails_only_gmail_retried(env_factory):
    env = env_factory(gmail_fail=True)
    env.approve_latest()
    rid = env.state["run_id"]
    first = env.executor().execute(rid)
    assert first["actions"][C.ACTION_NOTION]["status"] == C.ACTION_SUCCEEDED
    assert first["actions"][C.ACTION_GMAIL]["status"] == C.ACTION_FAILED
    assert not first["all_succeeded"]

    env.gmail.fail = False  # service recovers
    second = env.executor().execute(rid)
    assert second["results"][C.ACTION_NOTION].get("skipped") == "already succeeded"
    assert second["actions"][C.ACTION_GMAIL]["status"] == C.ACTION_SUCCEEDED
    assert len(env.notion.created) == 1 and len(env.gmail.drafts_created) == 1
    assert env.repo.get_action(rid, C.ACTION_GMAIL)["attempts"] == 2


def test_notion_failure_recorded_separately(env_factory):
    env = env_factory(notion_fail=True)
    env.approve_latest()
    out = env.executor().execute(env.state["run_id"])
    assert out["actions"][C.ACTION_NOTION]["status"] == C.ACTION_FAILED
    assert "unavailable" in out["actions"][C.ACTION_NOTION]["last_error"]
    assert out["actions"][C.ACTION_GMAIL]["status"] == C.ACTION_SUCCEEDED


def test_long_text_split_into_notion_rich_text_chunks():
    blocks = build_report_blocks({"run_id": "r", "date": "d", "weekly_pulse": "x" * 5000, "top_themes": []})
    para = blocks[1]["paragraph"]["rich_text"]
    assert len(para) == 3 and all(len(p["text"]["content"]) <= 1900 for p in para)


def test_create_database_uses_exact_schema():
    from src.integrations.notion_client import EXPECTED_PROPERTIES, create_pulse_database, parse_notion_id

    sent = {}

    class C:
        def request(self, path, method, body=None, **_):
            sent.update(path=path, method=method, body=body)
            return {"id": "db_new", "url": "https://notion.so/db_new"}

    url = "https://www.notion.so/My-Workspace/Product-Ops-1a2b3c4d5e6f47a8b9c0d1e2f3a4b5c6?pvs=4"
    out = create_pulse_database("k", url, client=C())
    assert out["database_id"] == "db_new"
    assert sent["path"] == "databases" and sent["method"] == "POST"
    assert sent["body"]["parent"]["page_id"] == parse_notion_id("1a2b3c4d5e6f47a8b9c0d1e2f3a4b5c6")
    assert sent["body"]["title"][0]["text"]["content"] == "Groww Weekly Product Pulse"
    props = sent["body"]["properties"]
    assert "title" in props["Title"]
    for name, typ in EXPECTED_PROPERTIES.items():
        assert typ in props[name]
    # The created schema passes the writer's own check.
    fake = FakeNotion()
    fake.properties = {n: {"type": next(iter(v))} for n, v in props.items()}
    info = NotionWriter("k", "db_new", client=fake).check_access()
    assert info["ok"] and info["missing_or_mismatched"] == []


def test_parse_notion_id_rejects_garbage():
    import pytest

    from src.integrations.notion_client import NotionError, parse_notion_id

    with pytest.raises(NotionError):
        parse_notion_id("https://example.com/no-id-here")
