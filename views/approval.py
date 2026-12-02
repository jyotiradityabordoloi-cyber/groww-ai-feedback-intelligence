"""Approval Center: previews, edit, reject, explicit confirmation, execution status.

Security boundary (unchanged backend): external writes only happen inside the
confirmation dialog after an explicit click, through ApprovalManager.approve() (version +
content hash) and ActionExecutor.execute() (MCP tools re-check approval). Opening this page
never writes anything.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from config import constants as C
from src.approval.action_executor import ActionExecutor
from src.approval.approval_manager import ApprovalError
from src.integrations.notion_client import build_report_blocks
from ui.components import banner, doc_html, esc, html_block, page_header, pill, section_header, timeline
from ui.context import get_ctx, run_status, workflow_steps
from views._common import need_run, run_eyebrow

# Checks a reviewer can fix by editing; any other failed check blocks approval.
ACTION_LABEL = {C.ACTION_NOTION: "Notion entry", C.ACTION_GMAIL: "Gmail draft"}
EDITABLE_CHECKS = {"Pulse ≤ 250 words", "Fee explanation ≤ 6 bullets"}


def _notion_preview_html(payload: dict) -> str:
    out = []
    for blk in build_report_blocks(payload):
        typ = blk["type"]
        if typ == "code":
            continue  # structured JSON is shown in an expander
        text = "".join(rt["text"]["content"] for rt in blk[typ].get("rich_text", []))
        if typ.startswith("heading"):
            out.append(f'<div class="gfi-doc-h">{esc(text)}</div>')
        elif typ == "bulleted_list_item":
            out.append(f'<div class="gfi-doc">• {esc(text)}</div>')
        elif typ == "quote":
            out.append(f'<div class="gfi-quote">{doc_html(text)}</div>')
        else:
            out.append(doc_html(text))
    return "".join(out)


def _structured_json(payload: dict) -> str:
    for blk in build_report_blocks(payload):
        if blk["type"] == "code":
            return "".join(rt["text"]["content"] for rt in blk["code"]["rich_text"])
    return "{}"


def _run_execution(ctx, run_id: str) -> None:
    with st.spinner("Creating the Notion entry, then the Gmail draft…"):
        try:
            out = ActionExecutor(ctx.settings, ctx.repo, ctx.approvals).execute(run_id)
        except ApprovalError as exc:
            st.session_state["exec_flash"] = ("red", f"Blocked: {exc}")
            return
    msgs = []
    for action, res in out["results"].items():
        name = ACTION_LABEL.get(action, action)
        if res.get("skipped"):
            msgs.append(f"{name} already created (not repeated)")
        elif res.get("ok"):
            msgs.append(f"{name} created")
        else:
            msgs.append(f"{name} failed — {res.get('error')}")
    st.session_state["exec_flash"] = ("green" if out["all_succeeded"] else "amber", " · ".join(msgs))


@st.dialog("Confirm approval and execution", width="large")
def _confirm_dialog(run_id: str, version: int, content_hash: str, email: dict, retry_only: bool) -> None:
    ctx = get_ctx()
    if retry_only:
        st.markdown("This retries **only the actions that have not succeeded** for the already-approved version. "
                    "Succeeded actions are never repeated.")
    else:
        st.markdown("You are approving exactly the content shown on the Approval Center page.")
    html_block(
        f'<dl class="gfi-meta"><dt>Content lock</dt><dd class="gfi-mono" title="{esc(content_hash)}">'
        f'{esc(content_hash[:12])}…</dd>'
        f'<dt>Notion</dt><dd>1 new entry in “{esc(C.NOTION_DATABASE_NAME)}” (existing entries are never overwritten)</dd>'
        f'<dt>Gmail</dt><dd>1 <b>unsent draft</b> to {esc(email.get("to") or "no recipient")} — the app cannot send email</dd>'
        f'<dt>Subject</dt><dd>{esc(email.get("subject"))}</dd></dl>')
    st.write("")
    ok = st.checkbox("I have reviewed the Notion and Gmail previews and want these external actions to run.",
                     key="confirm_tick")
    c1, c2 = st.columns(2)
    if c1.button("Cancel", width="stretch", key="dlg_cancel"):
        st.rerun()
    if c2.button("Retry failed actions" if retry_only else "Approve and execute", type="primary",
                 disabled=not ok, width="stretch", key="dlg_confirm"):
        if not retry_only:
            try:
                ctx.approvals.approve(run_id, version, content_hash, approver="streamlit-user")
            except ApprovalError as exc:
                st.error(str(exc))
                return
        _run_execution(ctx, run_id)
        st.rerun()


@st.dialog("Reject this version")
def _reject_dialog(run_id: str, version: int) -> None:
    ctx = get_ctx()
    st.markdown("Rejecting records your decision; nothing is written to Notion or Gmail for this version.")
    reason = st.text_area("Reason (recorded in the audit log)", key="reject_reason")
    if st.button("Reject version", type="primary", key="dlg_reject"):
        ctx.approvals.reject(run_id, version, reason.strip())
        st.session_state["exec_flash"] = ("amber", "Report rejected.")
        st.rerun()


def _action_card(name: str, row: dict, extra: str = "") -> str:
    status = row.get("status") or "not_started"
    parts = [f'<div class="gfi-row between"><span class="gfi-theme-name">{esc(name)}</span>{pill(status)}</div>']
    meta = []
    if (row.get("attempts") or 0) > 1:
        meta.append(f"<dt>Attempts</dt><dd>{esc(row.get('attempts'))}</dd>")
    if row.get("external_url"):
        meta.append(f"<dt>Link</dt><dd><a href='{esc(row['external_url'])}' target='_blank' rel='noopener'>Open</a></dd>")
    if row.get("last_error"):
        meta.append(f"<dt>Error</dt><dd style='color:var(--red)'>{esc(row['last_error'])}</dd>")
    if meta:
        parts.append(f'<dl class="gfi-meta" style="margin-top:8px">{"".join(meta)}</dl>')
    if extra:
        parts.append(f'<div class="gfi-subtle" style="margin-top:6px">{extra}</div>')
    return '<div class="gfi-card">' + "".join(parts) + "</div>"


def render() -> None:
    ctx = get_ctx()
    page_header("Approval Center", "Review the exact content that would be written. Nothing leaves this app "
                                   "until you approve it.", icon_name="verified_user")
    state = need_run(ctx)
    if not state:
        return
    rid = state["run_id"]
    status = run_status(ctx, rid)
    latest = status["approval"]
    st.caption(run_eyebrow(state))

    flash = st.session_state.pop("exec_flash", None)
    if flash:
        banner("Result", esc(flash[1]), tone=flash[0])
        st.write("")
    if not latest:
        banner("No approval request exists for this run", "Only completed analyses create an approval request.",
               tone="amber")
        return

    content = latest["content"]
    np_, email = content["notion_payload"], content["email"]
    # Version only matters once the content has been edited; the content hash lives in the confirm dialog.
    html_block('<div class="gfi-flow">'
               + pill(latest["status"])
               + (pill(f"Edited · version {latest['version']}", "gray", dot=False) if latest["version"] > 1 else "")
               + f'<span class="gfi-subtle">Notion</span>{pill(status["notion"].get("status") or "not_started")}'
               + f'<span class="gfi-subtle">Gmail draft</span>{pill(status["gmail"].get("status") or "not_started")}'
               + "</div>")

    val = state.get("validation_results") or {}
    blocking = [c for c in val.get("checks", []) if not c["passed"] and c["name"] not in EDITABLE_CHECKS]
    if blocking:
        st.write("")
        banner("Approval blocked by analysis checks an edit cannot fix",
               esc(", ".join(c["name"] for c in blocking)) + ". Reject this version and re-run the analysis.",
               tone="red")

    main, side = st.columns([7, 3], gap="medium")
    with main:
        n_col, g_col = st.columns(2, gap="small")
        with n_col:
            section_header("Notion entry", f"New page in “{esc(C.NOTION_DATABASE_NAME)}”"
                           + ("" if ctx.settings.notion_configured else " · <b>Notion is not connected</b>"))
            with st.container(border=True, height=600, key="card_ap_notion"):
                html_block(f'<dl class="gfi-meta"><dt>Title</dt><dd>Weekly Product Pulse — {esc(np_["date"])}</dd>'
                           f'<dt>Reviews</dt><dd>{esc(np_["reviews_analyzed"])}</dd>'
                           f'<dt>Top themes</dt><dd>{esc(", ".join(np_["top_themes"]))}</dd></dl>'
                           + _notion_preview_html(np_))
            with st.expander("Structured payload (JSON)"):
                st.code(_structured_json(np_), language="json")
        with g_col:
            section_header("Gmail draft", "The app cannot send email; you send it from Gmail.")
            with st.container(border=True, height=600, key="card_ap_gmail"):
                html_block(f'<dl class="gfi-meta"><dt>To</dt><dd>{esc(email["to"] or "No recipient (draft only)")}</dd>'
                           f'<dt>Subject</dt><dd>{esc(email["subject"])}</dd>'
                           f'<dt>Status</dt><dd>{pill("Unsent draft", "blue")}</dd></dl>'
                           + doc_html(email["body"], "margin-top:0.8rem"))

        # ------------------------------------------------------------ edit
        with st.expander("Edit before approving", expanded=False):
            if latest["status"] == C.APPROVAL_APPROVED:
                banner("Editing invalidates the current approval",
                       "A new version is created and must be approved again.", tone="amber")
            with st.form("edit_form"):
                to = st.text_input("Email recipient (optional)", email["to"])
                pulse_text = st.text_area("Weekly pulse", np_["weekly_pulse"], height=320)
                fee_ok = np_.get("fee_explanation_status") == "complete"
                heading = st.text_input("Fee explanation heading", np_.get("fee_explanation_heading") or "",
                                        disabled=not fee_ok)
                bullets = st.text_area("Fee explanation bullets (one per line, max 6)",
                                       "\n".join(np_["explanation_bullets"]), height=180, disabled=not fee_ok,
                                       help="Every amount must appear in the official source text, or approval is refused.")
                if st.form_submit_button("Save as new version", type="primary", disabled=ctx.settings.demo_mode):
                    try:
                        kw = {"pulse_text": pulse_text, "recipient": to}
                        if fee_ok:
                            kw.update(fee_heading=heading, fee_bullets=bullets.splitlines())
                        row = ctx.approvals.edit(rid, **kw)
                        st.session_state["exec_flash"] = ("blue", f"Saved version {row['version']} (pending approval).")
                        st.rerun()
                    except ApprovalError as exc:
                        st.error(str(exc))

        # ---------------------------------------------------------- actions
        section_header("Decision")
        notion_s, gmail_s = status["notion"].get("status"), status["gmail"].get("status")
        failed = [a for a, s in ((C.ACTION_NOTION, notion_s), (C.ACTION_GMAIL, gmail_s)) if s != C.ACTION_SUCCEEDED]
        b1, b2, _ = st.columns([2, 1, 2])
        demo = ctx.settings.demo_mode
        if demo:
            banner("Approval is turned off in this showcase",
                   "In the full app, approving creates one Notion entry and one unsent Gmail draft from exactly "
                   "this content.", tone="blue")
            st.write("")
        if latest["status"] == C.APPROVAL_PENDING:
            if b1.button("Approve and execute…", type="primary", disabled=bool(blocking) or demo, key="ap_approve",
                         width="stretch"):
                _confirm_dialog(rid, latest["version"], latest["content_hash"], email, retry_only=False)
            if b2.button("Reject…", key="ap_reject", width="stretch", disabled=demo):
                _reject_dialog(rid, latest["version"])
        elif latest["status"] == C.APPROVAL_APPROVED:
            if failed:
                if b1.button(f"Retry: {', '.join(ACTION_LABEL.get(a, a) for a in failed)}…", type="primary",
                             key="ap_retry", width="stretch"):
                    _confirm_dialog(rid, latest["version"], latest["content_hash"], email, retry_only=True)
            else:
                banner("Notion entry and Gmail draft created", tone="green")
        elif latest["status"] == C.APPROVAL_REJECTED:
            banner("This version was rejected", esc(latest.get("note") or "No reason given.") +
                   " No external actions will run for it.", tone="red")

    with side:
        section_header("Workflow")
        with st.container(border=True, key="card_ap_timeline"):
            timeline(workflow_steps(state, status))
        section_header("External actions")
        html_block(_action_card("Notion entry", status["notion"]))
        html_block(_action_card("Gmail draft", status["gmail"]))

    with st.expander("Activity log"):
        ev = pd.DataFrame(status["events"])
        st.dataframe(ev, width="stretch", hide_index=True) if not ev.empty else st.caption("No events.")
    with st.expander("Approval history"):
        st.dataframe(pd.DataFrame([{k: v for k, v in a.items() if k != "content"} for a in ctx.repo.list_approvals(rid)]),
                     width="stretch", hide_index=True)
