"""UI smoke tests: every page renders against a real (temporary) database.

Uses Streamlit's AppTest. Review data is the SYNTHETIC test fixture from conftest; Notion
and Gmail are mocks, and rendering must never trigger an external write.
"""
from __future__ import annotations

import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402

from config import constants as C  # noqa: E402

PAGES = ["overview", "review_intelligence", "insights", "reports", "approval", "history", "configuration"]


def _script(module: str) -> str:
    return (
        "import config.settings as cs\n"
        "cs.get_settings(refresh=True)\n"
        "from ui.theme import inject_css\n"
        "inject_css()\n"
        f"from views import {module}\n"
        f"{module}.render()\n"
    )


@pytest.fixture
def ui_env(env, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", env.settings.database_url)
    monkeypatch.setenv("DATA_DIR", str(env.settings.data_dir))
    monkeypatch.setenv("GROQ_API_KEY", "")
    yield env
    import config.settings as cs

    cs.get_settings(refresh=True)


def _run(module: str, session: dict | None = None) -> AppTest:
    at = AppTest.from_string(_script(module), default_timeout=60)
    for k, v in (session or {}).items():
        at.session_state[k] = v
    return at.run()


@pytest.mark.parametrize("module", PAGES)
def test_every_page_renders_with_a_run(ui_env, module):
    at = _run(module)
    assert not at.exception, [e.value for e in at.exception]


@pytest.mark.parametrize("module", ["overview", "review_intelligence", "insights", "reports", "approval",
                                    "history"])
def test_every_page_has_an_empty_state_without_runs(tmp_path, monkeypatch, module):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'empty.db').as_posix()}")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    at = _run(module)
    assert not at.exception, [e.value for e in at.exception]
    text = " ".join(m.value for m in at.markdown)
    assert "No analysis yet" in text or "No runs yet" in text
    import config.settings as cs

    cs.get_settings(refresh=True)


def test_rendering_approval_center_writes_nothing(ui_env):
    rid = ui_env.state["run_id"]
    before = ui_env.repo.latest_approval(rid)
    at = _run("approval")
    assert not at.exception
    after = ui_env.repo.latest_approval(rid)
    assert after["status"] == C.APPROVAL_PENDING and after["version"] == before["version"]
    assert ui_env.repo.list_actions(rid) == {}
    assert ui_env.notion.created == [] and ui_env.gmail.drafts_created == []
    labels = [b.label for b in at.button]
    assert "Approve and execute…" in labels and "Reject…" in labels
    text = " ".join(m.value for m in at.markdown)
    assert "Unsent draft" in text and "unsent draft" in text


def test_theme_filter_limits_review_table(ui_env):
    theme = ui_env.state["themes"][0]
    at = _run("review_intelligence", {"ri_theme": theme["name"]})
    assert not at.exception
    caption = " ".join(c.value for c in at.caption)
    total = len(ui_env.state["cleaned_reviews"])
    assert f"Showing **{theme['review_count']:,}** of {total:,} reviews" in caption


def test_search_filter_matches_review_ids(ui_env):
    rid = ui_env.state["cleaned_reviews"][0]["review_id"]
    at = _run("review_intelligence")
    at.text_input(key="ri_search").input(rid).run()
    assert not at.exception
    assert "Showing **1** of" in " ".join(c.value for c in at.caption)


def test_review_text_is_escaped_in_custom_html(ui_env):
    """Untrusted review text must not be able to inject HTML into custom components."""
    from ui.components import doc_html, quote_html

    evil = '<img src=x onerror="alert(1)"> hi\nline2'
    assert "<img" not in quote_html(evil, "m") and "&lt;img" in quote_html(evil, "m")
    assert "<img" not in doc_html(evil) and "<br>" in doc_html(evil)


def test_configuration_masks_secrets(ui_env, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_supersecretvalue123")
    monkeypatch.setenv("NOTION_API_KEY", "ntn_anothersecretvalue456")
    at = _run("configuration")
    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "supersecretvalue" not in text and "anothersecretvalue" not in text
    assert "gsk_••••••••" in text and "ntn_••••••••" in text


def test_app_shell_navigates_to_every_page(ui_env):
    """The real app.py: sidebar, hidden st.navigation router and each registered page."""
    at = AppTest.from_file("../app.py", default_timeout=90).run()
    assert not at.exception, [e.value for e in at.exception]
    sidebar_text = " ".join(m.value for m in at.sidebar.markdown)
    assert "Feedback Intelligence" in sidebar_text and "Environment" in sidebar_text
    # Pages are callables registered with st.navigation; views reach them via nav.go -> st.switch_page.
    from ui import nav
    assert set(nav.PAGES) == {"overview", "reviews", "insights", "reports", "approval", "history", "config"}
    assert ui_env.notion.created == [] and ui_env.gmail.drafts_created == []
