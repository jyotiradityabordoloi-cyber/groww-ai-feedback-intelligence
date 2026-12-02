"""Showcase mode: the bundled run loads into an empty database, and demo settings drop Notion/Gmail."""
from __future__ import annotations

from config.settings import Settings, _write_gmail_token_from_env
from src.database.run_repository import RunRepository
from src.database.showcase import SHOWCASE_FILE, load_showcase_if_empty


def test_bundled_run_loads_once(tmp_path):
    url = f"sqlite:///{(tmp_path / 'show.db').as_posix()}"
    assert SHOWCASE_FILE.exists()
    assert load_showcase_if_empty(url) is True
    assert load_showcase_if_empty(url) is False  # not loaded twice
    repo = RunRepository(url)
    runs = repo.list_runs(limit=5)
    assert len(runs) == 1
    run = repo.get_run(runs[0]["run_id"])
    assert len(run["cleaned_reviews"]) == 1000
    approvals = repo.list_approvals(runs[0]["run_id"])
    assert [a["status"] for a in approvals] == ["pending"]


def test_demo_mode_ignores_integrations(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("NOTION_API_KEY", "secret")
    monkeypatch.setenv("NOTION_DATABASE_ID", "db")
    monkeypatch.setenv("GMAIL_TOKEN_FILE", str(tmp_path / "token.json"))
    monkeypatch.setenv("GMAIL_TOKEN_JSON", '{"token": "x"}')
    s = Settings.from_env()
    assert s.demo_mode and not s.notion_configured
    _write_gmail_token_from_env(s)
    assert not (tmp_path / "token.json").exists()


def test_gmail_token_written_from_env_when_not_demo(tmp_path, monkeypatch):
    monkeypatch.delenv("DEMO_MODE", raising=False)
    monkeypatch.setenv("GMAIL_TOKEN_FILE", str(tmp_path / "token.json"))
    monkeypatch.setenv("GMAIL_TOKEN_JSON", '{"token": "x"}')
    s = Settings.from_env()
    _write_gmail_token_from_env(s)
    assert (tmp_path / "token.json").read_text(encoding="utf-8") == '{"token": "x"}'
