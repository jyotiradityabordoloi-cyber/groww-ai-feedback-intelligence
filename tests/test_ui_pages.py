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
    # No real services in UI tests: the sidebar's cached read-only status check must find nothing to call.
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("NOTION_API_KEY", "")
    monkeypatch.setenv("NOTION_DATABASE_ID", "")
    monkeypatch.setenv("GMAIL_TOKEN_FILE", str(env.settings.data_dir / "no_token.json"))
    monkeypatch.setenv("GMAIL_CREDENTIALS_FILE", str(env.settings.data_dir / "no_credentials.json"))
    import config.settings as cs

    # app.py reads the process-wide cached settings: point them at the temporary database,
    # never the real one.
    assert cs.get_settings(refresh=True).database_url == env.settings.database_url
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
    assert "Unsent draft" in text and "cannot send email" in text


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
    assert "Feedback Intelligence" in sidebar_text and "System Status" in sidebar_text
    # Pages are callables registered with st.navigation; views reach them via nav.go -> st.switch_page.
    from ui import nav
    assert set(nav.PAGES) == {"overview", "reviews", "insights", "reports", "approval", "history", "config"}
    assert ui_env.notion.created == [] and ui_env.gmail.drafts_created == []


# ------------------------------------------------------------------ onboarding
def test_tutorial_starts_on_first_visit_and_not_after_skip(ui_env):
    at = AppTest.from_file("../app.py", default_timeout=90).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["tour_step"] == 0  # welcome modal for a first-time user

    from ui import onboarding

    ui_env.repo.set_setting("local", onboarding.SETTING_KEY, "skipped")
    again = AppTest.from_file("../app.py", default_timeout=90).run()  # a new browser session / restart
    assert again.session_state["tour_step"] is None


def test_tutorial_does_not_return_after_completion(ui_env):
    from ui import onboarding

    ui_env.repo.set_setting("local", onboarding.SETTING_KEY, "completed")
    at = AppTest.from_file("../app.py", default_timeout=90).run()
    assert not at.exception and at.session_state["tour_step"] is None


def test_tutorial_steps_navigate_and_persist(ui_env):
    """Drive the step card on the Review Intelligence page: Next, Previous, Finish."""
    script = (
        "import config.settings as cs\ncs.get_settings(refresh=True)\n"
        "from ui.theme import inject_css\ninject_css()\n"
        "from views import review_intelligence\nreview_intelligence.render()\n"
        "from ui import onboarding\nonboarding.render('reviews')\n"
    )
    at = AppTest.from_string(script, default_timeout=60)
    at.session_state["tour_step"] = 1
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    text = " ".join(m.value for m in at.markdown)
    assert "STEP 1 OF 3" in text and "Google Play" in text
    at.button(key="tour_next").click().run()
    assert at.session_state["tour_step"] == 2
    assert "STEP 2 OF 3" in " ".join(m.value for m in at.markdown)
    at.button(key="tour_prev").click().run()
    assert at.session_state["tour_step"] == 1
    at.button(key="tour_next").click().run()
    at.button(key="tour_next").click().run()
    assert at.session_state["tour_step"] == 3
    assert "Approve reports" in " ".join(m.value for m in at.markdown)
    at.button(key="tour_finish").click().run()
    assert at.session_state["tour_step"] is None
    from ui import onboarding

    assert ui_env.repo.get_setting("local", onboarding.SETTING_KEY) == "completed"


def test_tutorial_skip_from_step_persists(ui_env):
    script = (
        "import config.settings as cs\ncs.get_settings(refresh=True)\n"
        "from ui import onboarding\nonboarding.render('reviews')\n"
    )
    at = AppTest.from_string(script, default_timeout=60)
    at.session_state["tour_step"] = 2
    at.run()
    at.button(key="tour_skip").click().run()
    from ui import onboarding

    assert at.session_state["tour_step"] is None
    assert ui_env.repo.get_setting("local", onboarding.SETTING_KEY) == "skipped"


def test_replay_restarts_tutorial(ui_env):
    from ui import onboarding

    ui_env.repo.set_setting("local", onboarding.SETTING_KEY, "completed")
    at = _run("configuration")
    assert not at.exception
    at.button(key="cfg_replay").click().run()
    assert at.session_state["tour_step"] == 0
    # Replaying does not erase the stored outcome until the user finishes or skips again.
    assert ui_env.repo.get_setting("local", onboarding.SETTING_KEY) == "completed"


# ------------------------------------------------------------------- assistant
def test_assistant_answers_are_grounded_in_run_data(ui_env):
    from ui.assistant import answer

    s = ui_env.state
    ids = {r["review_id"] for r in s["cleaned_reviews"]}
    for qid in ("complaints", "fees", "increasing", "features"):
        html_out = answer(qid, s)
        assert html_out
        for rid in [r for r in ids if r in html_out]:
            text = next(r["review_text"] for r in s["cleaned_reviews"] if r["review_id"] == rid)
            from ui.components import esc

            assert esc(text) in html_out  # quoted verbatim alongside its ID
    assert "Not enough evidence" in answer("fees", {**s, "fee_issue": {"status": "insufficient_evidence"}})


def test_review_rows_open_details(ui_env):
    at = _run("review_intelligence")
    first = next(b for b in at.button if b.key and b.key.startswith("open_"))
    first.click().run()
    assert not at.exception
    assert "Review detail" in " ".join(m.value for m in at.markdown)
