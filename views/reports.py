"""Reports: weekly pulse and fee explanation previews, sources, validation, export."""
from __future__ import annotations

import re

import streamlit as st

from ui import nav
from ui.components import banner, doc_html, esc, fmt_date, html_block, page_header, pill, section_header
from ui.context import get_ctx
from views._common import data_range, need_run, run_eyebrow, run_label


def _markdown_export(state: dict) -> str:
    pulse = state.get("weekly_pulse") or {}
    expl = state.get("fee_explanation") or {}
    fee = state.get("fee_issue") or {}
    sv = state.get("source_validation") or {}
    rng = data_range(state)
    lines = [f"# Weekly Product Pulse — {fmt_date(state.get('run_date'))}", "",
             f"- {run_label(state['run_id'])}",
             f"- Reviews analysed: {len(state.get('cleaned_reviews') or []):,}"
             + (f" (dated {fmt_date(rng[0])} – {fmt_date(rng[1])})" if rng else ""),
             f"- Checks: {'all passed' if (state.get('validation_results') or {}).get('passed') else 'some failed'}",
             "- Status: draft report (approval happens in the app)", "",
             "## Weekly product pulse", "", "```text", pulse.get("text", ""), "```", "",
             "## Customer support fee explanation", "", "```text", expl.get("text", ""), "```", ""]
    if fee.get("status") == "identified":
        lines += ["## Fee issue evidence", "", f"{len(fee['supporting_review_ids'])} reviews show this confusion.", ""]
    if sv.get("selected"):
        lines += ["## Official sources", ""] + [f"- [{s.get('title') or s['url']}]({s['url']}) — checked "
                                               f"{fmt_date(s.get('retrieved_at'))}" for s in sv["selected"]] + [""]
    return "\n".join(lines)


def render() -> None:
    ctx = get_ctx()
    head, act = st.columns([4, 1], vertical_alignment="bottom")
    with head:
        page_header("Reports", "Generated reports for the current run. Edits happen in the Approval Center.",
                    icon_name="description")
    state = need_run(ctx)
    if not state:
        return
    pulse = state.get("weekly_pulse") or {}
    expl = state.get("fee_explanation") or {}
    val = state.get("validation_results") or {}
    sv = state.get("source_validation") or {}
    with act:
        st.download_button("Export Markdown", _markdown_export(state).encode("utf-8"),
                           file_name=f"weekly_pulse_{state['run_id']}.md", mime="text/markdown",
                           key="rep_md", width="stretch",
                           help="Markdown copy of both reports. For a PDF, print this file or the Notion page.")
    st.caption(run_eyebrow(state))

    # One readiness line; the individual checks live in the expander at the bottom.
    checks = val.get("checks") or []
    failed = [c for c in checks if not c["passed"]]
    if val.get("passed"):
        html_block('<div class="gfi-flow">' + pill("Ready for approval", "green")
                   + f'<span class="gfi-subtle">All {len(checks)} quality checks passed</span></div>')
    else:
        html_block('<div class="gfi-flow">' + pill("Needs attention", "red")
                   + f'<span class="gfi-subtle">{len(failed)} quality check(s) failed — see below</span></div>')

    a, b = st.columns(2, gap="medium")
    with a:
        section_header("Weekly product pulse", f"Internal update · {pulse.get('word_count') or 0} words")
        with st.container(border=True, height=560, key="card_rep_pulse"):
            html_block(doc_html(pulse.get("text", "Not generated.")))
        if pulse.get("generator") == "deterministic-template":
            st.caption("Written with the built-in template because AI writing was unavailable.")
    with b:
        section_header("Customer support fee explanation", "Ready-to-share answer for support agents")
        with st.container(border=True, height=560, key="card_rep_fee"):
            html_block(doc_html(expl.get("text", "Not generated.")))
        for f in expl.get("flags") or []:
            # The validator names the internal search pattern; reviewers only need the conflict itself.
            readable = re.sub(r"Possible conflict on '.*?':", "Possible conflict:", f)
            banner("Source flag", esc(readable), tone="amber")
        for p in expl.get("problems") or []:
            st.caption(f"Note: {p}")

    section_header("Official sources", "Groww help pages the fee explanation is based on.")
    with st.container(border=True, key="card_rep_sources"):
        if not sv.get("selected"):
            st.caption("No sources needed: no recurring fee issue was found in this run.")
        for s in sv.get("selected") or []:
            html_block(f'<div class="gfi-list-item"><a href="{esc(s["url"])}" target="_blank" rel="noopener">'
                       f'{esc(s.get("title") or s["url"])}</a>'
                       f'<span class="gfi-subtle"> · checked {esc(fmt_date(s.get("retrieved_at")))}</span></div>')
        if sv.get("rejected"):
            with st.expander(f"{len(sv['rejected'])} page(s) not used"):
                for r in sv["rejected"]:
                    html_block(f'<div class="gfi-list-item"><span class="gfi-mono gfi-muted">{esc(r["url"])}</span>'
                               f'<div class="gfi-subtle">{esc(r["reason"])}</div></div>')
    with st.expander(f"Quality checks ({len(checks) - len(failed)} of {len(checks)} passed)", expanded=bool(failed)):
        with st.container(key="card_rep_checks"):
            for chk in val.get("checks") or []:
                html_block(f'<div class="gfi-row between gfi-list-item"><span style="font-size:0.86rem">{esc(chk["name"])}'
                           f'{f"<span class=gfi-subtle> · {esc(chk["detail"])}</span>" if chk.get("detail") else ""}</span>'
                           f'{pill("Pass", "green") if chk["passed"] else pill("Fail", "red")}</div>')
            if not val.get("checks"):
                st.caption("No validation results recorded.")
    if st.button("Go to Approval Center to edit or approve", key="rep_go_approval"):
        nav.go("approval")
