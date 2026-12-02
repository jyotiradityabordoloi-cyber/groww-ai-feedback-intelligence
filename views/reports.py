"""Reports: weekly pulse and fee explanation previews, sources, validation, export."""
from __future__ import annotations

import re

import streamlit as st

from config import constants as C
from ui import nav
from ui.components import banner, doc_html, esc, html_block, page_header, pill, section_header
from ui.context import get_ctx
from views._common import need_run, run_eyebrow


def _markdown_export(state: dict) -> str:
    pulse = state.get("weekly_pulse") or {}
    expl = state.get("fee_explanation") or {}
    fee = state.get("fee_issue") or {}
    sv = state.get("source_validation") or {}
    lines = [f"# Weekly Product Pulse — {state.get('run_date')}", "",
             f"- Run ID: `{state['run_id']}`",
             f"- Analysis period: {state.get('start_date')} – {state.get('end_date')}",
             f"- Reviews analysed: {len(state.get('cleaned_reviews') or [])}",
             f"- Pulse generator: {pulse.get('generator')} · fee explainer generator: {expl.get('generator')}",
             f"- Validation: {'passed' if (state.get('validation_results') or {}).get('passed') else 'failed'}",
             "- Status: generated report (approval is recorded separately in the app)", "",
             "## Weekly product pulse", "", "```text", pulse.get("text", ""), "```", "",
             "## Customer support fee explanation", "", "```text", expl.get("text", ""), "```", ""]
    if fee.get("status") == "identified":
        lines += ["## Fee issue evidence (review IDs)", "", ", ".join(f"`{i}`" for i in fee["supporting_review_ids"]), ""]
    if sv.get("selected"):
        lines += ["## Official sources", ""] + [f"- [{s.get('title')}]({s['url']}) — retrieved {s.get('retrieved_at')}"
                                               for s in sv["selected"]] + [""]
    if pulse.get("recommendation_evidence"):
        lines += ["## Recommendation evidence", ""] + [
            f"- **{e['theme']}** — {e['action']} (reviews: {', '.join(e['evidence_review_ids'])})"
            for e in pulse["recommendation_evidence"]] + [""]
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
                           key="rep_md", width="stretch")
    st.caption(run_eyebrow(state) + " · PDF export is not available (no PDF renderer in the backend); "
               "print the Markdown or export the approved Notion page instead.")

    words = pulse.get("word_count") or 0
    bullets = len(expl.get("bullets") or [])
    srcs = len(sv.get("selected") or []) if expl.get("status") == "complete" else 0
    html_block('<div class="gfi-flow">'
               + pill("Validation passed" if val.get("passed") else "Validation failed",
                      "green" if val.get("passed") else "red")
               + pill(f"Pulse {words}/{C.PULSE_MAX_WORDS} words", "green" if words <= C.PULSE_MAX_WORDS else "red")
               + pill(f"Fee bullets {bullets}/{C.FEE_MAX_BULLETS}", "green" if bullets <= C.FEE_MAX_BULLETS else "red")
               + pill(f"Official sources {srcs}/{C.REQUIRED_OFFICIAL_SOURCES}",
                      "green" if srcs >= C.REQUIRED_OFFICIAL_SOURCES else "amber")
               + pill(f"Explainer: {expl.get('status', 'none').replace('_', ' ')}",
                      "green" if expl.get("status") == "complete" else "amber")
               + "</div>")

    a, b = st.columns(2, gap="medium")
    with a:
        section_header("Weekly product pulse", f"Internal update · generator {esc(pulse.get('generator'))}")
        with st.container(border=True, height=560, key="card_rep_pulse"):
            html_block(doc_html(pulse.get("text", "Not generated.")))
        if pulse.get("recommendation_evidence"):
            with st.expander("Recommendation evidence (review IDs)"):
                for e in pulse["recommendation_evidence"]:
                    html_block(f'<div class="gfi-list-item"><b>{esc(e["theme"])}</b><div class="gfi-muted" '
                               f'style="font-size:0.86rem">{esc(e["action"])}</div><div class="gfi-mono gfi-subtle">'
                               f'{esc(", ".join(e["evidence_review_ids"]))}</div></div>')
    with b:
        section_header("Customer support fee explanation", f"Reusable snippet · generator {esc(expl.get('generator'))}")
        with st.container(border=True, height=560, key="card_rep_fee"):
            html_block(doc_html(expl.get("text", "Not generated.")))
        for f in expl.get("flags") or []:
            # The validator names the internal search pattern; reviewers only need the conflict itself.
            readable = re.sub(r"Possible conflict on '.*?':", "Possible conflict:", f)
            banner("Source flag", esc(readable), tone="amber")
        for p in expl.get("problems") or []:
            st.caption(f"Generation note: {p}")

    c, d = st.columns(2, gap="medium")
    with c:
        section_header("Official sources", "Only groww.in pages; each is fetched and re-validated every run.")
        with st.container(border=True, key="card_rep_sources"):
            if not sv:
                st.caption("No retrieval: no recurring fee issue was established for this run.")
            for s in sv.get("selected") or []:
                html_block(f'<div class="gfi-list-item">{pill("Used", "green")} '
                           f'<a href="{esc(s["url"])}" target="_blank" rel="noopener">{esc(s.get("title") or s["url"])}</a>'
                           f'<div class="gfi-subtle gfi-mono">{esc(s["url"])} · retrieved {esc(s.get("retrieved_at"))}</div></div>')
            for r in sv.get("rejected") or []:
                html_block(f'<div class="gfi-list-item">{pill("Rejected", "gray")} <span class="gfi-mono gfi-muted">'
                           f'{esc(r["url"])}</span><div class="gfi-subtle">{esc(r["reason"])}</div></div>')
    with d:
        section_header("Validation checks", "Hard limits and traceability rules applied to both reports.")
        with st.container(border=True, key="card_rep_checks"):
            for chk in val.get("checks") or []:
                html_block(f'<div class="gfi-row between gfi-list-item"><span style="font-size:0.86rem">{esc(chk["name"])}'
                           f'{f"<span class=gfi-subtle> · {esc(chk["detail"])}</span>" if chk.get("detail") else ""}</span>'
                           f'{pill("Pass", "green") if chk["passed"] else pill("Fail", "red")}</div>')
            if not val.get("checks"):
                st.caption("No validation results recorded.")
    if st.button("Go to Approval Center to edit or approve", key="rep_go_approval"):
        nav.go("approval")
