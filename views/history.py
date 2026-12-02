"""Run History: searchable runs, detail view, previous reports and run comparison."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from ui import nav
from ui.components import doc_html, esc, html_block, kpi_card, kpi_row, page_header, pill, section_header
from ui.context import get_ctx
from views._common import SOURCE_LABEL, run_label


def _when(run_id: str) -> str:
    """Run label without the 'Analysis · ' prefix, for tables and pickers."""
    return run_label(run_id).removeprefix("Analysis · ")


def _summary(ctx, run_id: str) -> dict:
    s = ctx.repo.get_run(run_id) or {}
    n = len(s.get("cleaned_reviews") or [])
    sent = s.get("sentiment_summary") or {}
    fee = s.get("fee_issue") or {}
    pct = lambda k: round(100 * sent.get(k, 0) / n, 1) if n else 0.0  # noqa: E731
    return {
        "state": s, "analysed": n, "positive_pct": pct("positive"), "negative_pct": pct("negative"),
        "themes": [t["name"] for t in s.get("themes") or []],
        "top": [t["name"] for t in s.get("top_themes") or []],
        "fee": fee.get("fee_name") if fee.get("status") == "identified" else "Insufficient evidence",
        "fee_evidence": fee.get("evidence_count", 0),
        "validation": (s.get("validation_results") or {}).get("passed"),
    }


def render() -> None:
    ctx = get_ctx()
    page_header("Run History", "Past analyses, their approval decision and what was created.",
                icon_name="history")
    runs = ctx.repo.list_runs(limit=200)
    if not runs:
        html_block('<div class="gfi-empty"><div class="t">No runs yet</div>'
                   '<div class="d">Runs appear here after the first analysis.</div></div>')
        if st.button("Start a new analysis", type="primary", key="rh_new"):
            nav.go("reviews", open_collect=True)
        return

    # run_id and created stay in the frame for selection and filtering but are not shown as columns.
    df = pd.DataFrame([{
        "run_id": r["run_id"], "created": (r["created_at"] or "")[:16].replace("T", " "),
        "analysis": _when(r["run_id"]), "source": SOURCE_LABEL.get(r["source"], r["source"]),
        "reviews": r["analyzed_reviews"], "top themes": ", ".join(r["top_themes"]),
        "approval": "failed run" if r["status"] == "failed" else r["approval_status"],
        "notion url": r["notion"].get("external_url"),
    } for r in runs])

    # --------------------------------------------------------------- filters
    f1, f2, f3 = st.columns([3, 2, 2])
    q = f1.text_input("Search themes", key="rh_q")
    appr = f2.multiselect("Approval status", sorted(df["approval"].unique()), key="rh_appr", placeholder="All")
    created = pd.to_datetime(df["created"]).dt.date
    dmin, dmax = created.min(), created.max()
    rng = f3.date_input("Created", (dmin, dmax), min_value=dmin, max_value=dmax, key="rh_dates")
    view = df
    if q:
        ql = q.lower()
        view = view[view["run_id"].str.lower().str.contains(ql, regex=False)
                    | view["top themes"].str.lower().str.contains(ql, regex=False)]
    if appr:
        view = view[view["approval"].isin(appr)]
    if isinstance(rng, (tuple, list)) and len(rng) == 2:
        c = pd.to_datetime(view["created"]).dt.date
        view = view[(c >= rng[0]) & (c <= rng[1])]

    st.caption(f"Showing **{len(view)}** of {len(df)} runs · select a row for details")
    event = st.dataframe(view, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                         key="rh_table", height=min(420, 38 * (len(view) + 1) + 4),
                         column_order=["analysis", "source", "reviews", "top themes", "approval", "notion url"],
                         column_config={"analysis": "Analysis", "source": "Source", "reviews": "Reviews",
                                        "top themes": "Top themes", "approval": "Approval",
                                        "notion url": st.column_config.LinkColumn("Notion page", display_text="Open")})
    rows = event.selection.rows if event and event.selection else []

    # ----------------------------------------------------------- run detail
    if rows:
        rid = view.iloc[rows[0]]["run_id"]
        sm = _summary(ctx, rid)
        s = sm["state"]
        section_header(run_label(rid))
        top_row = st.columns([4, 1], vertical_alignment="center")
        with top_row[0]:
            r = next(x for x in runs if x["run_id"] == rid)
            html_block('<div class="gfi-flow"><span class="gfi-subtle">Approval</span>'
                       + pill(r["approval_status"]) + '<span class="gfi-subtle">Notion</span>'
                       + pill(r["notion"].get("status") or "not_started") + '<span class="gfi-subtle">Gmail draft</span>'
                       + pill(r["gmail"].get("status") or "not_started") + "</div>")
        with top_row[1]:
            if st.button("Open this run", type="primary", key="rh_open", width="stretch"):
                nav.go("overview", run_id=rid)
        kpi_row([kpi_card("Reviews analysed", f"{sm['analysed']:,}", tone="blue", icon_name="forum"),
                 kpi_card("Positive", f"{sm['positive_pct']}%", tone="green", icon_name="sentiment_satisfied"), kpi_card("Negative", f"{sm['negative_pct']}%", tone="red", icon_name="sentiment_dissatisfied"),
                 kpi_card("Fee evidence", sm["fee_evidence"], esc(sm["fee"]), icon_name="stacks")])
        with st.expander("Weekly pulse from this run"):
            html_block(doc_html((s.get("weekly_pulse") or {}).get("text", "Not generated.")))
        with st.expander("Fee explanation from this run"):
            html_block(doc_html((s.get("fee_explanation") or {}).get("text", "Not generated.")))

    # ----------------------------------------------------------- comparison
    section_header("Compare runs", "Side-by-side numbers and themes for two analyses.")
    if len(df) < 2:
        st.caption("At least two runs are needed to compare.")
        return
    ids = df["run_id"].tolist()
    c1, c2 = st.columns(2)
    a = c1.selectbox("Run A", ids, index=1, key="rh_cmp_a", format_func=_when)
    b = c2.selectbox("Run B", ids, index=0, key="rh_cmp_b", format_func=_when)
    if a == b:
        st.caption("Choose two different runs.")
        return
    sa, sb = _summary(ctx, a), _summary(ctx, b)
    rows_cmp = [
        ("Reviews analysed", sa["analysed"], sb["analysed"]),
        ("Positive %", sa["positive_pct"], sb["positive_pct"]),
        ("Negative %", sa["negative_pct"], sb["negative_pct"]),
        ("Themes found", len(sa["themes"]), len(sb["themes"])),
        ("Fee issue", sa["fee"], sb["fee"]),
        ("Reviews showing fee confusion", sa["fee_evidence"], sb["fee_evidence"]),
        ("Quality checks", "passed" if sa["validation"] else "failed", "passed" if sb["validation"] else "failed"),
    ]
    st.dataframe(pd.DataFrame(rows_cmp, columns=["Metric", f"A · {_when(a)}", f"B · {_when(b)}"]).astype(str),
                 hide_index=True, width="stretch")
    t1, t2 = st.columns(2, gap="medium")
    common = set(sa["themes"]) & set(sb["themes"])
    for col, label, sm in ((t1, "A", sa), (t2, "B", sb)):
        with col:
            with st.container(border=True, key=f"card_cmp_{label}"):
                html_block(f'<div class="gfi-doc-h">Themes in run {label}</div>' + "".join(
                    f'<div class="gfi-list-item" style="font-size:0.88rem">{esc(n)} '
                    f'{pill("in both", "blue", dot=False) if n in common else ""}</div>' for n in sm["themes"])
                    or '<span class="gfi-subtle">No themes.</span>')
    st.caption("Themes are named separately in each run, so only identical names are marked “in both”.")
