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
    with st.spinner("Calling MCP tools: Notion entry, then Gmail draft…"):
        try:
            out = ActionExecutor(ctx.settings, ctx.repo, ctx.approvals).execute(run_id)
        except ApprovalError as exc:
            st.session_state["exec_flash"] = ("red", f"Blocked: {exc}")
            return
    msgs = []
    for action, res in out["results"].items():
        if res.get("skipped"):
            msgs.append(f"{action}: already succeeded (not repeated)")
        elif res.get("ok"):
            msgs.append(f"{action}: succeeded")
        else:
            msgs.append(f"{action}: failed — {res.get('error')}")
    st.session_state["exec_flash"] = ("green" if out["all_succeeded"] else "amber", " · ".join(msgs))


@st.dialog("Confirm approval and execution", width="large")
def _confirm_dialog(run_id: str, version: int, content_hash: str, email: dict, retry_only: bool) -> None:
    ctx = get_ctx()
    if retry_only:
        st.markdown("This retries **only the actions that have not succeeded** for the already-approved version. "
                    "Succeeded actions are never repeated.")
    else:
        st.markdown(f"You are approving **version {version}** of run `{run_id}`.")
    html_block(
        f'<dl class="gfi-meta"><dt>Content hash</dt><dd class="gfi-mono">{esc(content_hash)}</dd>'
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
    st.markdown(f"Rejecting **version {version}** records the decision; no external action will run for it.")
    reason = st.text_area("Reason (recorded in the audit log)", key="reject_reason")
    if st.button("Reject version", type="primary", key="dlg_reject"):
        ctx.approvals.reject(run_id, version, reason.strip())
        st.session_state["exec_flash"] = ("amber", f"Version {version} rejected.")
        st.rerun()


def _action_card(name: str, row: dict, extra: str = "") -> str:
    status = row.get("status") or "not_started"
    parts = [f'<div class="gfi-row between"><span class="gfi-theme-name">{esc(name)}</span>{pill(status)}</div>']
    meta = []
    if row:
        meta.append(f"<dt>Attempts</dt><dd>{esc(row.get('attempts'))}</dd>")
    if row.get("external_id"):
        meta.append(f"<dt>ID</dt><dd class='gfi-mono'>{esc(row['external_id'])}</dd>")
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
    html_block('<div class="gfi-flow">'
               + pill(f"Version {latest['version']}", "gray", dot=False)
               + pill(latest["status"])
               + f'<span class="gfi-subtle">Notion</span>{pill(status["notion"].get("status") or "not_started")}'
               + f'<span class="gfi-subtle">Gmail draft</span>{pill(status["gmail"].get("status") or "not_started")}'
               + f'<span class="gfi-subtle gfi-mono">hash {esc(latest["content_hash"][:12])}…</span></div>')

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
            section_header("Notion entry", f"New page in “{esc(C.NOTION_DATABASE_NAME)}” · "
                           + ("configured" if ctx.settings.notion_configured else "<b>not configured</b>"))
            with st.container(border=True, height=600, key="card_ap_notion"):
                html_block(f'<dl class="gfi-meta"><dt>Title</dt><dd>Weekly Product Pulse — {esc(np_["date"])}</dd>'
                           f'<dt>Run ID</dt><dd class="gfi-mono">{esc(np_["run_id"])}</dd>'
                           f'<dt>Reviews</dt><dd>{esc(np_["reviews_analyzed"])}</dd>'
                           f'<dt>Top themes</dt><dd>{esc(", ".join(np_["top_themes"]))}</dd></dl>'
                           + _notion_preview_html(np_))
            with st.expander("Structured payload (JSON)"):
                st.code(_structured_json(np_), language="json")
        with g_col:
            section_header("Gmail draft", "Created as an <b>unsent draft</b>. The app has no send capability.")
            with st.container(border=True, height=600, key="card_ap_gmail"):
                html_block(f'<dl class="gfi-meta"><dt>To</dt><dd>{esc(email["to"] or "No recipient (draft only)")}</dd>'
                           f'<dt>Subject</dt><dd>{esc(email["subject"])}</dd>'
                           f'<dt>Status</dt><dd>{pill("Unsent draft", "blue")}</dd></dl>'
                           + doc_html(email["body"], "margin-top:0.8rem"))

        # ------------------------------------------------------------ edit
        with st.expander("Edit content before approval — saving creates a new version",
                         expanded=False):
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
                if st.form_submit_button("Save as new version", type="primary"):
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
        if latest["status"] == C.APPROVAL_PENDING:
            if b1.button("Approve and execute…", type="primary", disabled=bool(blocking), key="ap_approve",
                         width="stretch"):
                _confirm_dialog(rid, latest["version"], latest["content_hash"], email, retry_only=False)
            if b2.button("Reject…", key="ap_reject", width="stretch"):
                _reject_dialog(rid, latest["version"])
        elif latest["status"] == C.APPROVAL_APPROVED:
            if failed:
                if b1.button(f"Retry: {', '.join(failed)}…", type="primary", key="ap_retry", width="stretch"):
                    _confirm_dialog(rid, latest["version"], latest["content_hash"], email, retry_only=True)
            else:
                banner("Both actions succeeded", "Retrying is not offered: it would not create anything new.",
                       tone="green")
        elif latest["status"] == C.APPROVAL_REJECTED:
            banner("This version was rejected", esc(latest.get("note") or "No reason given.") +
                   " No external actions will run for it.", tone="red")

    with side:
        section_header("Workflow")
        with st.container(border=True, key="card_ap_timeline"):
            timeline(workflow_steps(state, status))
        section_header("External actions")
        html_block(_action_card("Notion entry", status["notion"]))
        html_block(_action_card("Gmail draft", status["gmail"], "Drafts are never sent." if gmail_s else ""))

    with st.expander("Execution log"):
        ev = pd.DataFrame(status["events"])
        st.dataframe(ev, width="stretch", hide_index=True) if not ev.empty else st.caption("No events.")
    with st.expander("Approval history"):
        st.dataframe(pd.DataFrame([{k: v for k, v in a.items() if k != "content"} for a in ctx.repo.list_approvals(rid)]),
                     width="stretch", hide_index=True)
