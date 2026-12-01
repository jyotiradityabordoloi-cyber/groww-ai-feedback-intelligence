"""Streamlit interface: Groww AI Feedback Intelligence.

Run:  streamlit run app.py
"""
from __future__ import annotations

import dataclasses
import json
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

from config import constants as C
from config.settings import get_settings
from src.approval.action_executor import ActionExecutor
from src.approval.approval_manager import ApprovalError, ApprovalManager
from src.approval.audit_logger import AuditLogger
from src.database.db import init_db
from src.database.run_repository import RunRepository
from src.generation.groq_client import get_llm
from src.ingestion.csv_loader import CSVValidationError, dataframe_to_records, load_reviews_csv
from src.integrations.integration_status import integration_status
from src.integrations.notion_client import build_report_blocks
from src.retrieval.groww_sources import load_sources
from src.utils.logging import setup_logging
from src.workflow.graph import run_analysis
from src.workflow.nodes import WorkflowDeps

st.set_page_config(page_title="Groww Feedback Intelligence", page_icon="📊", layout="wide")

SETTINGS = get_settings()
setup_logging(SETTINGS.log_level)
init_db(SETTINGS.database_url)
REPO = RunRepository(SETTINGS.database_url)
AUDIT = AuditLogger(REPO, SETTINGS.data_dir / "exports" / "audit_log.jsonl")
APPROVALS = ApprovalManager(REPO, AUDIT)

# Checks a reviewer can fix by editing; any other failed check blocks approval.
EDITABLE_CHECKS = {"Pulse ≤ 250 words", "Fee explanation ≤ 6 bullets"}

STATUS_COLORS = {
    "pending": "orange", "approved": "green", "rejected": "red", "superseded": "gray",
    "succeeded": "green", "failed": "red", "in_progress": "orange", "not_started": "gray",
}


def badge(label: str, value: str) -> str:
    return f"**{label}:** :{STATUS_COLORS.get(value, 'blue')}[{value}]"


def current_run() -> dict | None:
    rid = st.session_state.get("run_id")
    if not rid:
        runs = REPO.list_runs(limit=1)
        rid = runs[0]["run_id"] if runs else None
        st.session_state["run_id"] = rid
    return REPO.get_run(rid) if rid else None


def need_run() -> dict | None:
    state = current_run()
    if not state:
        st.info("No analysis yet. Go to **Review Intelligence** to collect reviews or upload a CSV.")
    elif state.get("run_status") == "failed":
        st.error(f"Run {state['run_id']} failed: {state.get('error')}")
        return None
    return state


# ======================================================================= pages
def page_overview():
    st.title("Overview")
    state = current_run()
    status = integration_status(SETTINGS)
    if state:
        st.caption(f"Run `{state['run_id']}` · created {state.get('run_date')} · source {state.get('source')}")
        c = st.columns(5)
        c[0].metric("Reviews collected", state.get("total_reviews", 0))
        c[1].metric("Reviews analysed", len(state.get("cleaned_reviews") or []))
        s = state.get("sentiment_summary") or {}
        c[2].metric("Positive", s.get("positive", 0))
        c[3].metric("Neutral", s.get("neutral", 0))
        c[4].metric("Negative", s.get("negative", 0))
        st.markdown(f"**Analysis period:** {state.get('start_date')} – {state.get('end_date')}")
        fee = state.get("fee_issue") or {}
        st.markdown(f"**Fee-related complaints (evidence):** {fee.get('evidence_count', 0)} · "
                    f"status `{fee.get('status')}`")
        st.subheader("Top three themes")
        for t in state.get("top_themes") or []:
            st.markdown(f"{t['rank']}. **{t['name']}** — {t['review_count']} reviews ({t['percentage']}%), "
                        f"analytical priority {t['priority_score']}")
        if not state.get("top_themes"):
            st.warning("No themes established for this run (insufficient evidence).")
        latest = APPROVALS.current(state["run_id"]) or {}
        actions = REPO.list_actions(state["run_id"])
        st.subheader("Processing status")
        st.markdown(" · ".join([
            badge("Report", "generated"),
            badge("Approval", latest.get("status", "none")),
            badge("Notion", actions.get(C.ACTION_NOTION, {}).get("status", "not_started")),
            badge("Gmail draft", actions.get(C.ACTION_GMAIL, {}).get("status", "not_started")),
        ]))
    else:
        st.info("No analysis yet. Start in **Review Intelligence**.")
    st.subheader("Integrations")
    cols = st.columns(4)
    cols[0].markdown(badge("Groq", "configured" if status["groq"]["configured"] else "not configured"))
    cols[1].markdown(badge("Notion", "configured" if status["notion"]["configured"] else "not configured"))
    cols[2].markdown(badge("Gmail", "authorised" if status["gmail"]["authorised"] else "not authorised"))
    cols[3].markdown(badge("MCP", status["mcp"]["transport"]))


def page_reviews():
    st.title("Review Intelligence")
    with st.expander("Collect or upload reviews", expanded=not st.session_state.get("run_id")):
        source = st.radio("Source", ["Google Play (live)", "Upload CSV"], horizontal=True)
        default_end = date.today()
        c1, c2, c3 = st.columns(3)
        start = c1.date_input("Start date", default_end - timedelta(weeks=SETTINGS.review_window_weeks) + timedelta(days=1))
        end = c2.date_input("End date", default_end)
        max_reviews = c3.number_input("Max reviews (Google Play)", 50, 50000, SETTINGS.max_reviews, step=250)
        upload = st.file_uploader("Reviews CSV (review_text, review_date, rating; review_id recommended)",
                                  type=["csv"]) if source == "Upload CSV" else None
        if st.button("Run analysis", type="primary"):
            settings = dataclasses.replace(SETTINGS, max_reviews=int(max_reviews))
            records = None
            src = "google_play"
            if source == "Upload CSV":
                if upload is None:
                    st.error("Choose a CSV file first.")
                    st.stop()
                try:
                    records = dataframe_to_records(load_reviews_csv(upload.getvalue()))
                except CSVValidationError as exc:
                    st.error(f"CSV rejected: {exc}")
                    st.stop()
                src = "csv_upload"
            try:
                llm = get_llm(settings)
            except Exception as exc:
                st.warning(f"Groq unavailable ({exc}); using deterministic generators.")
                llm = None
            deps = WorkflowDeps(settings=settings, repo=REPO, llm=llm)
            with st.status("Running analysis workflow…", expanded=False) as box:
                state = run_analysis(deps, src, records, start.isoformat(), end.isoformat())
                box.update(label=f"Finished: {state.get('run_status')}",
                           state="error" if state.get("run_status") == "failed" else "complete")
            st.session_state["run_id"] = state["run_id"]
            st.rerun()

    state = need_run()
    if not state:
        return
    coll = state.get("collection") or {}
    st.caption(f"Run `{state['run_id']}` · {coll.get('mode')} · stopped: {coll.get('stopped_because', '-')} · "
               f"embeddings: {state.get('embedding_backend')}")
    vs = state.get("validation_summary") or {}
    c = st.columns(5)
    c[0].metric("Rows received", vs.get("total_rows", 0))
    c[1].metric("Valid", vs.get("valid_rows", 0))
    c[2].metric("Invalid (flagged)", vs.get("invalid_rows", 0))
    c[3].metric("Duplicates removed", len(state.get("duplicates_removed") or []))
    c[4].metric("Outside window", state.get("outside_window", 0))
    if coll.get("stopped_because") == "max_reviews_reached":
        st.info("The collection cap was reached: only the newest reviews in the window were analysed. "
                "Raise *Max reviews* to cover the full window.")
    if state.get("invalid_rows"):
        with st.expander(f"Invalid rows ({len(state['invalid_rows'])}) — reported, not silently dropped"):
            st.dataframe(pd.DataFrame(state["invalid_rows"]), width="stretch")

    reviews = pd.DataFrame(state.get("cleaned_reviews") or [])
    themes = state.get("themes") or []
    if not reviews.empty:
        name_by_id = {t["theme_id"]: t["name"] for t in themes}
        reviews["theme"] = reviews["theme_id"].map(lambda x: name_by_id.get(x, "unassigned") if pd.notna(x) else "unassigned")
        g1, g2 = st.columns(2)
        sent = reviews["sentiment"].value_counts().reset_index()
        sent.columns = ["sentiment", "reviews"]
        g1.plotly_chart(px.pie(sent, names="sentiment", values="reviews", title="Sentiment distribution", hole=0.45,
                               color="sentiment", color_discrete_map={"positive": "#2e7d32", "neutral": "#9e9e9e",
                                                                      "negative": "#c62828"}),
                        width="stretch")
        if themes:
            tdf = pd.DataFrame([{"theme": t["name"], "reviews": t["review_count"], "priority": t["priority_score"]}
                                for t in themes])
            g2.plotly_chart(px.bar(tdf, x="reviews", y="theme", orientation="h", title="Theme distribution",
                                   hover_data=["priority"]), width="stretch")
        st.caption(state.get("clustering", {}).get("note", ""))

    st.subheader("Themes")
    st.caption("Priority score = analytical priority (frequency, negative share, recency, severity terms). "
               "It is not a measure of business impact.")
    for t in themes:
        with st.expander(f"#{t['rank']} {t['name']} — {t['review_count']} reviews ({t['percentage']}%) · "
                         f"priority {t['priority_score']}"):
            st.write(t["description"])
            st.json({"sentiment": t["sentiment_distribution"], "priority_components": t.get("priority_components"),
                     "keywords": t["keywords"], "name_source": t.get("name_source")}, expanded=False)
            for ex in t["supporting_examples"]:
                st.markdown(f"> {ex['review_text']}\n\n`{ex['review_id']}` · ★{ex['rating']} · {ex['review_date']}")

    st.subheader("Customer quotes (verbatim)")
    for q in state.get("quotes") or []:
        st.markdown(f"> {q['quote']}\n\n`{q['review_id']}` · ★{q['rating']} · {q['review_date']} · theme: {q['theme_name']}")
    if (state.get("quotes_result") or {}).get("note"):
        st.warning(state["quotes_result"]["note"])

    st.subheader("Fee confusion")
    fee = state.get("fee_issue") or {}
    if fee.get("status") == "identified":
        st.markdown(f"**{fee['fee_name']}** — {fee['evidence_count']} independent reviews · confidence "
                    f"{fee['confidence']} ({fee['confidence_level']}, heuristic)")
        st.write(fee["confusion_description"])
        st.dataframe(pd.DataFrame(fee["evidence"])[["review_id", "review_date", "rating", "fee_terms",
                                                     "confusion_signals", "review_text"]], width="stretch")
    else:
        st.warning(f"Insufficient evidence. {fee.get('confusion_description', '')}")
    st.caption(f"Candidate counts per fee category: {fee.get('candidate_counts')}")

    if not reviews.empty:
        st.subheader("Reviews")
        st.dataframe(reviews[["review_id", "review_date", "rating", "sentiment", "theme", "review_text"]],
                     width="stretch", height=360)


def page_reports():
    st.title("AI Generated Reports")
    state = need_run()
    if not state:
        return
    pulse = state.get("weekly_pulse") or {}
    expl = state.get("fee_explanation") or {}
    val = state.get("validation_results") or {}
    st.markdown(badge("Report status", "generated") + "  ·  editing happens in the Approval Center "
                "(edits create a new version)")
    a, b = st.columns(2)
    with a:
        st.subheader("Weekly product pulse")
        st.caption(f"{pulse.get('word_count')} / {C.PULSE_MAX_WORDS} words · generator: {pulse.get('generator')}")
        st.text(pulse.get("text", ""))
        if pulse.get("recommendation_evidence"):
            with st.expander("Recommendation evidence (review IDs)"):
                st.json(pulse["recommendation_evidence"])
    with b:
        st.subheader("Customer support fee explanation")
        st.caption(f"status: `{expl.get('status')}` · generator: {expl.get('generator')}")
        st.text(expl.get("text", ""))
        for f in expl.get("flags") or []:
            st.warning(f)
        for p in expl.get("problems") or []:
            st.info(p)
    st.subheader("Official sources")
    sv = state.get("source_validation") or {}
    if sv:
        for s in sv.get("selected", []):
            st.markdown(f"- ✅ [{s.get('title')}]({s['url']}) · retrieved {s.get('retrieved_at')}")
        for r in sv.get("rejected", []):
            st.markdown(f"- ❌ {r['url']} — {r['reason']}")
    else:
        st.caption("No retrieval: no recurring fee issue was established.")
    st.subheader("Validation")
    st.markdown(badge("Validation", "succeeded" if val.get("passed") else "failed"))
    st.dataframe(pd.DataFrame(val.get("checks") or []), width="stretch")


def page_approval():
    st.title("Approval Center")
    state = need_run()
    if not state:
        return
    rid = state["run_id"]
    latest = APPROVALS.current(rid)
    if not latest:
        st.warning("No approval request exists for this run.")
        return
    content = latest["content"]
    actions = REPO.list_actions(rid)
    st.markdown(" · ".join([
        badge("Report", "generated"), badge(f"Approval v{latest['version']}", latest["status"]),
        badge("Notion", actions.get(C.ACTION_NOTION, {}).get("status", "not_started")),
        badge("Gmail draft", actions.get(C.ACTION_GMAIL, {}).get("status", "not_started")),
    ]))
    st.caption(f"Content hash `{latest['content_hash'][:16]}…` — approval is bound to this exact version.")

    val = state.get("validation_results") or {}
    blocking = [c for c in val.get("checks", []) if not c["passed"] and c["name"] not in EDITABLE_CHECKS]
    if blocking:
        st.error("Analysis validation failed on checks an edit cannot fix: "
                 + ", ".join(c["name"] for c in blocking) + ". Reject and re-run the analysis.")

    t1, t2, t3 = st.tabs(["Notion entry preview", "Gmail draft preview", "Edit before approval"])
    with t1:
        st.markdown(f"**Destination:** Notion database `{C.NOTION_DATABASE_NAME}` "
                    f"({'configured' if SETTINGS.notion_configured else 'NOT configured'}) — a new dated entry is "
                    "appended; existing entries are never overwritten.")
        np_ = content["notion_payload"]
        st.markdown(f"**Title:** Weekly Product Pulse — {np_['date']} · **Run ID:** `{np_['run_id']}` · "
                    f"**Reviews analysed:** {np_['reviews_analyzed']}")
        for blk in build_report_blocks(np_):
            typ = blk["type"]
            text = "".join(rt["text"]["content"] for rt in blk[typ].get("rich_text", []))
            if typ.startswith("heading"):
                st.markdown(f"#### {text}")
            elif typ == "bulleted_list_item":
                st.markdown(f"- {text}")
            elif typ == "quote":
                st.markdown("> " + text.replace("\n", "  \n> "))
            elif typ == "code":
                with st.expander("Structured payload (JSON)"):
                    st.code(text, language="json")
            else:
                st.text(text)
    with t2:
        e = content["email"]
        st.markdown(f"**To:** {e['to'] or '(no recipient — draft only)'}  \n**Subject:** {e['subject']}")
        st.caption("A draft is created in Gmail. Nothing is sent. There is no send tool.")
        st.text(e["body"])
    with t3:
        if latest["status"] == C.APPROVAL_APPROVED:
            st.info("Saving an edit creates a new version and invalidates the current approval.")
        with st.form("edit"):
            to = st.text_input("Email recipient (optional)", content["email"]["to"])
            pulse_text = st.text_area("Weekly pulse", content["notion_payload"]["weekly_pulse"], height=380)
            fee_ok = content["notion_payload"].get("fee_explanation_status") == "complete"
            heading = st.text_input("Fee explanation heading", content["notion_payload"].get("fee_explanation_heading") or "",
                                    disabled=not fee_ok)
            bullets = st.text_area("Fee explanation bullets (one per line, max 6)",
                                   "\n".join(content["notion_payload"]["explanation_bullets"]), height=200,
                                   disabled=not fee_ok)
            if st.form_submit_button("Save as new version"):
                try:
                    kw = {"pulse_text": pulse_text, "recipient": to}
                    if fee_ok:
                        kw.update(fee_heading=heading, fee_bullets=bullets.splitlines())
                    row = APPROVALS.edit(rid, **kw)
                    st.success(f"Saved version {row['version']} (pending approval).")
                    st.rerun()
                except ApprovalError as exc:
                    st.error(str(exc))

    st.divider()
    c1, c2, c3 = st.columns(3)
    if latest["status"] == C.APPROVAL_PENDING:
        if c1.button("Approve and execute", type="primary", disabled=bool(blocking)):
            try:
                APPROVALS.approve(rid, latest["version"], latest["content_hash"], approver="streamlit-user")
            except ApprovalError as exc:
                st.error(str(exc))
                st.stop()
            _execute(rid)
        reason = c2.text_input("Rejection reason", key="reject_reason")
        if c2.button("Reject"):
            APPROVALS.reject(rid, latest["version"], reason)
            st.rerun()
    elif latest["status"] == C.APPROVAL_APPROVED:
        failed = [a for a in (C.ACTION_NOTION, C.ACTION_GMAIL) if actions.get(a, {}).get("status") != C.ACTION_SUCCEEDED]
        if failed and c1.button(f"Execute / retry: {', '.join(failed)}", type="primary"):
            _execute(rid)
        if not failed:
            st.success("Both actions succeeded. Retrying is not offered: it would not create anything new.")
    elif latest["status"] == C.APPROVAL_REJECTED:
        st.warning(f"Rejected: {latest.get('note') or 'no reason given'}. No external actions will run.")

    st.subheader("Execution status")
    for a in (C.ACTION_NOTION, C.ACTION_GMAIL):
        row = actions.get(a)
        if row:
            st.markdown(badge(a.title(), row["status"]) + f" · attempts {row['attempts']}"
                        + (f" · ID `{row['external_id']}`" if row.get("external_id") else "")
                        + (f" · [open]({row['external_url']})" if row.get("external_url") else "")
                        + (f"  \n:red[{row['last_error']}]" if row.get("last_error") else ""))
    with st.expander("Execution log"):
        st.dataframe(pd.DataFrame(AUDIT.events(rid)), width="stretch")
    with st.expander("Approval history"):
        st.dataframe(pd.DataFrame([{k: v for k, v in a.items() if k != "content"} for a in REPO.list_approvals(rid)]),
                     width="stretch")


def _execute(rid: str):
    with st.spinner("Calling MCP tools (Notion entry, Gmail draft)…"):
        try:
            out = ActionExecutor(SETTINGS, REPO, APPROVALS).execute(rid)
        except ApprovalError as exc:
            st.error(f"Blocked: {exc}")
            return
    for a, r in out["results"].items():
        (st.success if r.get("ok") else st.error)(f"{a}: {r.get('data') if r.get('ok') else r.get('error')}")
    st.rerun()


def page_history():
    st.title("Run History")
    runs = REPO.list_runs()
    if not runs:
        st.info("No runs yet.")
        return
    df = pd.DataFrame([{
        "run_id": r["run_id"], "created": r["created_at"], "source": r["source"], "period": r["period"],
        "reviews": r["total_reviews"], "analysed": r["analyzed_reviews"], "top themes": ", ".join(r["top_themes"]),
        "fee": r["fee_issue_status"], "approval": r["approval_status"],
        "notion": r["notion"].get("status", "not_started"), "notion url": r["notion"].get("external_url"),
        "gmail draft": r["gmail"].get("status", "not_started"), "status": r["status"],
    } for r in runs])
    st.dataframe(df, width="stretch")
    choice = st.selectbox("Open run", [r["run_id"] for r in runs],
                          index=next((i for i, r in enumerate(runs) if r["run_id"] == st.session_state.get("run_id")), 0))
    if st.button("Load run"):
        st.session_state["run_id"] = choice
        st.rerun()


def page_config():
    st.title("Configuration")
    st.subheader("Settings (secrets are never displayed)")
    st.table(pd.DataFrame(SETTINGS.public_view().items(), columns=["setting", "value"]))
    problems = SETTINGS.validate()
    for e in problems["errors"]:
        st.error(e)
    for w in problems["warnings"]:
        st.warning(w)
    st.subheader("Connection status")
    live = st.button("Check connections (read-only calls)")
    st.json(integration_status(SETTINGS, live=live))
    st.subheader("Official Groww source list")
    st.json(load_sources(SETTINGS.official_sources_file), expanded=False)
    st.subheader("MCP tools exposed")
    st.markdown("- `append_weekly_pulse_to_notion` — new Notion entry for an approved run\n"
                "- `create_gmail_draft` — unsent draft only\n\nThere is no email-sending tool.")


PAGES = {
    "Overview": page_overview,
    "Review Intelligence": page_reviews,
    "AI Reports": page_reports,
    "Approval Center": page_approval,
    "Run History": page_history,
    "Configuration": page_config,
}
def _go(page: str) -> None:
    st.session_state["page"] = page


# Navigation lives at the top of every page (a collapsed sidebar hid it in narrow windows).
st.session_state.setdefault("page", "Overview")
choice = st.segmented_control("Page", list(PAGES), key="page", label_visibility="collapsed") or "Overview"

_run = current_run()
if _run:
    _latest = APPROVALS.current(_run["run_id"]) or {}
    st.caption(f"Current run: `{_run['run_id']}` · approval: **{_latest.get('status', 'none')}**")
    if _latest.get("status") == C.APPROVAL_PENDING and choice != "Approval Center":
        box = st.container(border=True)
        box.markdown("**A report is waiting for your approval.** Nothing is written to Notion or Gmail until "
                     "you approve it.")
        box.button("Review and approve →", type="primary", on_click=_go, args=("Approval Center",))
PAGES[choice]()
