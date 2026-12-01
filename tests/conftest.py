"""Shared fixtures.

All review texts in this file are SYNTHETIC TEST FIXTURES written for unit
tests. They are not customer feedback and are never used as such.
Notion and Gmail are mocked; no external writes happen in tests.
"""
from __future__ import annotations

import itertools
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import Settings  # noqa: E402
from src.database.db import init_db  # noqa: E402
from src.database.run_repository import RunRepository  # noqa: E402

TODAY = date(2026, 11, 30)


@pytest.fixture
def settings(tmp_path) -> Settings:
    (tmp_path / "data").mkdir()
    return Settings(
        groq_api_key="",
        embedding_backend="tfidf",
        mcp_transport="inprocess",
        database_url=f"sqlite:///{(tmp_path / 't.db').as_posix()}",
        data_dir=tmp_path / "data",
        gmail_credentials_file=tmp_path / "missing_credentials.json",
        gmail_token_file=tmp_path / "missing_token.json",
        notion_api_key="test-notion-key",
        notion_database_id="db_test",
        min_fee_evidence=3,
    )


@pytest.fixture
def repo(settings) -> RunRepository:
    init_db(settings.database_url)
    return RunRepository(settings.database_url)


# ----------------------------------------------------------- synthetic data
_TOPICS = {
    "withdrawal": [
        "withdrawal of my funds has been pending for five days and support does not reply",
        "unable to withdraw money to my bank account, withdrawal request stuck again",
        "my withdrawal is delayed every time, money stuck in the wallet for days",
        "withdraw funds option failed twice and the amount is still not credited to bank",
    ],
    "crash": [
        "the app crashes on login every morning when the market opens",
        "app keeps crashing after the latest update, cannot open the portfolio screen",
        "login fails with an error and the app crashes, very frustrating during trading hours",
        "frequent crash and freeze on the order screen, had to reinstall the app",
    ],
    "dp": [
        "why were dp charges deducted when I sold shares, nobody told me about this charge",
        "hidden dp charges deducted on every sell order, this was not mentioned anywhere",
        "I did not know about the depository dp charge, it was deducted without informing me",
        "what is this dp charges deduction on my sell transaction? not clear at all",
    ],
    "easy": [
        "very simple interface and easy to start investing in mutual funds as a beginner",
        "easy to use platform, smooth sip setup and clean design for new investors",
        "simple and smooth experience for mutual fund sip investing, great for beginners",
        "clean easy interface, starting a sip took two minutes, helpful for beginners",
    ],
}


def make_reviews(per_topic: int = 8, topics: tuple[str, ...] = ("withdrawal", "crash", "dp", "easy"),
                 start_id: int = 1) -> list[dict[str, Any]]:
    """Build SYNTHETIC reviews: distinct IDs and slightly varied text per topic."""
    out = []
    counter = itertools.count(start_id)
    for topic in topics:
        templates = _TOPICS[topic]
        for i in range(per_topic):
            n = next(counter)
            text = templates[i % len(templates)] + f" (case {n})"
            rating = 5 if topic == "easy" else (1 if i % 3 else 2)
            out.append({
                "review_id": f"syn_{n:04d}",
                "review_text": text,
                "rating": rating,
                "review_date": (TODAY - timedelta(days=(n * 3) % 70)).isoformat(),
                "source": "synthetic_test_fixture",
            })
    return out


# ------------------------------------------------------------- fake HTTP
PRICING_HTML = """<html><head><title>Brokerage Charges &amp; Pricing | Groww</title></head><body>
<nav>Brokerage calculator Estimate charges for your trade</nav>
<main><h2>DP charges (per sell transaction)</h2><p>DP charges: Depository ₹3.5 and Groww ₹16.5 per sell transaction</p>
<p>Equity Brokerage ₹20 or 0.1% per executed order whichever is lower</p></main></body></html>"""
CALC_HTML = """<html><head><title>Brokerage Calculator | Groww</title></head><body>
<nav>Brokerage calculator Estimate charges for your trade</nav>
<main><p>A DP charge of ₹16.5 plus depository charges applies when shares are sold from your demat account.</p>
<p>DP charges are levied once per scrip per day on sell transactions.</p></main></body></html>"""
NOT_FOUND_HTML = """<html><head></head><body><nav>Brokerage calculator Estimate charges for your trade</nav>
<p>Page not found</p></body></html>"""


class FakeHttp:
    def __init__(self, pages: dict[str, tuple[int, str]] | None = None):
        self.pages = pages or {
            "https://groww.in/pricing": (200, PRICING_HTML),
            "https://groww.in/calculators/brokerage-calculator": (200, CALC_HTML),
        }
        self.calls: list[str] = []

    def __call__(self, url: str):
        self.calls.append(url)
        status, html = self.pages.get(url, (200, NOT_FOUND_HTML))
        return status, url, html


# ------------------------------------------------------------ fake Notion
class FakeNotion:
    """Mimics notion_client.Client for the calls NotionWriter makes. Counts writes."""

    def __init__(self, fail_create: bool = False):
        self.created: list[dict] = []
        self.updated: list[dict] = []
        self.fail_create = fail_create
        self.properties = {
            "Title": {"type": "title"}, "Run Date": {"type": "date"}, "Reviews Analyzed": {"type": "number"},
            "Top Themes": {"type": "rich_text"}, "Identified Fee Issue": {"type": "rich_text"},
            "Approval Status": {"type": "select"}, "Notion Write Status": {"type": "select"},
            "Gmail Draft Status": {"type": "select"}, "Run ID": {"type": "rich_text"},
        }
        fake = self

        class Pages:
            def create(self, **kw):
                if fake.fail_create:
                    raise RuntimeError("Notion API unavailable (mock)")
                page = {"id": f"page_{len(fake.created) + 1}", "url": f"https://notion.so/page_{len(fake.created) + 1}", **kw}
                fake.created.append(page)
                return page

            def update(self, **kw):
                fake.updated.append(kw)
                return kw

        class Children:
            def append(self, **kw):
                return kw

        class Blocks:
            children = Children()

        self.pages = Pages()
        self.blocks = Blocks()

    def request(self, path: str, method: str, body: dict | None = None, **_):
        if path.endswith("/query"):
            rid = body["filter"]["rich_text"]["equals"]
            hits = [p for p in self.created
                    if p["properties"]["Run ID"]["rich_text"][0]["text"]["content"] == rid]
            return {"results": hits}
        return {"properties": self.properties, "title": [{"plain_text": "Groww Weekly Product Pulse"}]}


# ----------------------------------------------------- analysed-run fixture
class Env:
    def __init__(self, settings, repo, records=None, notion_fail=False, gmail_fail=False, http=None):
        from src.integrations.gmail_client import GmailDraftClient
        from src.integrations.notion_client import NotionWriter
        from src.mcp_server.server import WriteToolService
        from src.retrieval.official_source_fetcher import OfficialSourceFetcher
        from src.workflow.nodes import WorkflowDeps

        self.settings, self.repo = settings, repo
        self.notion = FakeNotion(fail_create=notion_fail)
        self.gmail = FakeGmailService(fail=gmail_fail)
        self.http = http or FakeHttp()
        self.service = WriteToolService(
            settings, repo,
            notion_factory=lambda: NotionWriter("k", "db_test", client=self.notion),
            gmail_factory=lambda: GmailDraftClient(service=self.gmail),
        )
        self.deps = WorkflowDeps(settings=settings, repo=repo, llm=None, fetcher=OfficialSourceFetcher(self.http),
                                 executor_service=self.service, recipient="team@example.com")
        self.records = records if records is not None else make_reviews(per_topic=8)

    def analyse(self):
        from src.workflow.graph import run_analysis

        self.state = run_analysis(self.deps, "csv_upload", self.records, end_date=TODAY.isoformat())
        return self.state

    @property
    def approvals(self):
        return self.deps.approvals

    def executor(self):
        from src.approval.action_executor import ActionExecutor

        return ActionExecutor(self.settings, self.repo, self.approvals, service=self.service)

    def approve_latest(self):
        latest = self.approvals.current(self.state["run_id"])
        return self.approvals.approve(self.state["run_id"], latest["version"], latest["content_hash"])


@pytest.fixture
def env(settings, repo):
    e = Env(settings, repo)
    e.analyse()
    return e


@pytest.fixture
def env_factory(settings, repo):
    def make(**kw):
        e = Env(settings, repo, **kw)
        e.analyse()
        return e
    return make


# ------------------------------------------------------------- fake Gmail
class FakeGmailService:
    """Mimics the googleapiclient Gmail resource. Any send call is recorded (and must never happen)."""

    def __init__(self, fail: bool = False):
        self.drafts_created: list[dict] = []
        self.send_calls: list[Any] = []
        self.fail = fail
        svc = self

        class _Exec:
            def __init__(self, fn):
                self.fn = fn

            def execute(self):
                return self.fn()

        class Drafts:
            def create(self, userId, body):
                def run():
                    if svc.fail:
                        raise RuntimeError("Gmail API unavailable (mock)")
                    d = {"id": f"draft_{len(svc.drafts_created) + 1}", "message": {"id": "msg", "labelIds": ["DRAFT"]},
                         "body": body}
                    svc.drafts_created.append(d)
                    return d
                return _Exec(run)

            def list(self, userId, maxResults=25):
                return _Exec(lambda: {"drafts": [{"id": d["id"]} for d in svc.drafts_created]})

            def get(self, userId, id, format="full"):
                def run():
                    import base64
                    import email

                    d = next(d for d in svc.drafts_created if d["id"] == id)
                    msg = email.message_from_bytes(base64.urlsafe_b64decode(d["body"]["message"]["raw"]))
                    headers = [{"name": k, "value": v} for k, v in msg.items()]
                    return {"id": d["id"], "message": {"id": "msg", "labelIds": ["DRAFT"], "payload": {"headers": headers}}}
                return _Exec(run)

            def send(self, *a, **kw):
                svc.send_calls.append((a, kw))
                raise AssertionError("send must never be called")

        class Messages:
            def send(self, *a, **kw):
                svc.send_calls.append((a, kw))
                raise AssertionError("send must never be called")

        class Users:
            def drafts(self):
                return Drafts()

            def messages(self):
                return Messages()

        self._users = Users()

    def users(self):
        return self._users
