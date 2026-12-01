"""Design tokens and global CSS for the Streamlit UI.

Motion follows a crisp-dashboard rule set: only colour/background transitions on hover
(gated behind real hover devices), a 0.97 press scale on buttons, nothing that animates
on page load, and all motion disabled under prefers-reduced-motion.
"""
from __future__ import annotations

import streamlit as st

TOKENS = {
    "bg": "#141518",
    "surface": "#1C1E22",
    "surface_2": "#22252A",
    "border": "#2C2F35",
    "border_soft": "#25282D",
    "text": "#E7E8EB",
    "muted": "#A2A7B0",
    "subtle": "#767C86",
    "accent": "#E0705B",
    "accent_soft": "rgba(224,112,91,0.14)",
    "blue": "#7FA6EE",
    "green": "#3DB688",
    "amber": "#E3A64B",
    "red": "#E5615A",
    "gray": "#8A9099",
}

SENTIMENT_COLORS = {"positive": TOKENS["green"], "neutral": TOKENS["gray"], "negative": TOKENS["red"]}

_CSS = """
<style>
:root {
  --bg: %(bg)s; --surface: %(surface)s; --surface-2: %(surface_2)s; --border: %(border)s;
  --border-soft: %(border_soft)s; --text: %(text)s; --muted: %(muted)s; --subtle: %(subtle)s;
  --accent: %(accent)s; --accent-soft: %(accent_soft)s; --blue: %(blue)s; --green: %(green)s;
  --amber: %(amber)s; --red: %(red)s; --gray: %(gray)s;
  --ease-out: cubic-bezier(0.23, 1, 0.32, 1);
  --radius: 12px;
}

/* ---------- layout ---------- */
.block-container { padding-top: 2.2rem; padding-bottom: 4rem; max-width: 1280px; }
header[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { min-width: 256px !important; max-width: 256px !important; }
[data-testid="stSidebarHeader"] { padding-bottom: 0; height: 1rem; }
[data-testid="stSidebarUserContent"] { padding-top: 0.25rem; }
hr { border-color: var(--border-soft) !important; margin: 0.75rem 0 !important; }
.tnum { font-variant-numeric: tabular-nums; }

/* ---------- typography ---------- */
h1, h2, h3 { letter-spacing: -0.01em; }
.gfi-eyebrow { color: var(--subtle); font-size: 0.8rem; font-weight: 500; margin-bottom: 0.3rem; }
.gfi-title { color: var(--text); font-size: 1.7rem; font-weight: 650; line-height: 1.2; margin: 0; }
.gfi-subtitle { color: var(--muted); font-size: 0.95rem; margin-top: 0.35rem; }
.gfi-section { margin: 1.4rem 0 0.6rem; }
.gfi-section h3 { font-size: 1.02rem; font-weight: 600; color: var(--text); margin: 0; padding: 0; }
.gfi-section p { color: var(--muted); font-size: 0.86rem; margin: 0.2rem 0 0; }
.gfi-muted { color: var(--muted); }
.gfi-subtle { color: var(--subtle); font-size: 0.82rem; }
.gfi-mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 0.8rem; }

/* ---------- cards ---------- */
.gfi-card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 1rem 1.1rem; }
.gfi-card + .gfi-card { margin-top: 0.75rem; }
.gfi-kpi-label { color: var(--muted); font-size: 0.8rem; font-weight: 500;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.gfi-kpi-value { color: var(--text); font-size: 1.75rem; font-weight: 650; line-height: 1.15;
  margin-top: 0.35rem; font-variant-numeric: tabular-nums; }
.gfi-kpi-sub { color: var(--subtle); font-size: 0.8rem; margin-top: 0.3rem;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.gfi-kpi { border-top: 2px solid transparent; }
.gfi-kpi.tone-accent { border-top-color: var(--accent); }
.gfi-kpi.tone-green { border-top-color: var(--green); }
.gfi-kpi.tone-red { border-top-color: var(--red); }
.gfi-kpi.tone-amber { border-top-color: var(--amber); }
.gfi-kpi.tone-blue { border-top-color: var(--blue); }

/* ---------- pills ---------- */
.gfi-pill { display: inline-flex; align-items: center; gap: 6px; padding: 2px 9px; border-radius: 999px;
  font-size: 0.76rem; font-weight: 500; line-height: 1.6; white-space: nowrap;
  border: 1px solid transparent; }
.gfi-pill::before { content: ""; width: 6px; height: 6px; border-radius: 50%%; background: currentColor; }
.gfi-pill.nodot::before { display: none; }
.gfi-pill.tone-green { color: var(--green); background: rgba(61,182,136,0.12); }
.gfi-pill.tone-amber { color: var(--amber); background: rgba(227,166,75,0.12); }
.gfi-pill.tone-red { color: var(--red); background: rgba(229,97,90,0.12); }
.gfi-pill.tone-blue { color: var(--blue); background: rgba(127,166,238,0.12); }
.gfi-pill.tone-gray { color: var(--muted); background: rgba(138,144,153,0.12); }
.gfi-pill.tone-accent { color: var(--accent); background: var(--accent-soft); }
.gfi-chip { display: inline-block; padding: 1px 8px; margin: 0 4px 4px 0; border-radius: 6px;
  background: var(--surface-2); border: 1px solid var(--border-soft); color: var(--muted); font-size: 0.76rem; }

/* ---------- banner ---------- */
.gfi-banner { display: flex; gap: 12px; align-items: flex-start; border-radius: var(--radius);
  padding: 0.85rem 1rem; border: 1px solid; margin-bottom: 0.6rem; }
.gfi-banner .t { font-weight: 600; color: var(--text); font-size: 0.92rem; }
.gfi-banner .d { color: var(--muted); font-size: 0.86rem; margin-top: 2px; }
.gfi-banner.tone-amber { background: rgba(227,166,75,0.07); border-color: rgba(227,166,75,0.35); }
.gfi-banner.tone-red { background: rgba(229,97,90,0.07); border-color: rgba(229,97,90,0.35); }
.gfi-banner.tone-blue { background: rgba(127,166,238,0.06); border-color: rgba(127,166,238,0.3); }
.gfi-banner.tone-green { background: rgba(61,182,136,0.06); border-color: rgba(61,182,136,0.3); }
.gfi-banner .ico { width: 8px; height: 8px; border-radius: 50%%; margin-top: 7px; flex: none; }
.gfi-banner.tone-amber .ico { background: var(--amber); } .gfi-banner.tone-red .ico { background: var(--red); }
.gfi-banner.tone-blue .ico { background: var(--blue); } .gfi-banner.tone-green .ico { background: var(--green); }

/* ---------- themes / insights ---------- */
.gfi-rank { display: inline-flex; align-items: center; justify-content: center; width: 22px; height: 22px;
  border-radius: 6px; background: var(--surface-2); border: 1px solid var(--border); color: var(--muted);
  font-size: 0.75rem; font-weight: 600; flex: none; }
.gfi-row { display: flex; align-items: center; gap: 10px; }
.gfi-row.between { justify-content: space-between; }
.gfi-theme-name { font-weight: 600; color: var(--text); font-size: 0.98rem; }
.gfi-stats { display: flex; flex-wrap: wrap; gap: 18px; margin: 0.7rem 0 0.6rem; }
.gfi-stat .v { font-weight: 600; color: var(--text); font-variant-numeric: tabular-nums; }
.gfi-stat .l { color: var(--subtle); font-size: 0.76rem; }
.gfi-sbar { display: flex; height: 6px; border-radius: 4px; overflow: hidden; background: var(--surface-2); }
.gfi-sbar > span { display: block; height: 100%%; }
.gfi-legend { display: flex; gap: 14px; margin-top: 6px; color: var(--subtle); font-size: 0.76rem; }
.gfi-legend i { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 5px; }
.gfi-list-item { padding: 0.7rem 0; border-top: 1px solid var(--border-soft); }
.gfi-list-item:first-child { border-top: none; padding-top: 0.2rem; }

/* ---------- quotes ---------- */
.gfi-quote { border-left: 2px solid var(--accent); padding: 0.15rem 0 0.15rem 0.85rem; margin: 0.6rem 0; }
.gfi-quote .q { color: var(--text); font-size: 0.92rem; line-height: 1.5; }
.gfi-quote .m { color: var(--subtle); font-size: 0.76rem; margin-top: 4px; }

/* ---------- timeline ---------- */
.gfi-tl { list-style: none; margin: 0; padding: 0; }
.gfi-tl li { position: relative; padding: 0 0 0.95rem 1.5rem; }
.gfi-tl li:last-child { padding-bottom: 0; }
.gfi-tl li::before { content: ""; position: absolute; left: 4px; top: 16px; bottom: -2px; width: 1px;
  background: var(--border); }
.gfi-tl li:last-child::before { display: none; }
.gfi-tl .dot { position: absolute; left: 0; top: 5px; width: 9px; height: 9px; border-radius: 50%%;
  background: var(--surface); border: 2px solid var(--gray); }
.gfi-tl .done .dot, .gfi-tl li.done .dot { background: var(--green); border-color: var(--green); }
.gfi-tl li.current .dot { background: var(--amber); border-color: var(--amber); }
.gfi-tl li.failed .dot { background: var(--red); border-color: var(--red); }
.gfi-tl li.skipped .dot { border-color: var(--subtle); border-style: dashed; }
.gfi-tl .t { color: var(--text); font-size: 0.88rem; font-weight: 500; }
.gfi-tl li.todo .t, .gfi-tl li.skipped .t { color: var(--muted); }
.gfi-tl .d { color: var(--subtle); font-size: 0.78rem; margin-top: 1px; }
.gfi-flow { display: flex; flex-wrap: wrap; gap: 6px 4px; align-items: center; }
.gfi-flow .sep { color: var(--subtle); font-size: 0.8rem; }

/* ---------- empty state ---------- */
.gfi-empty { text-align: center; padding: 2.4rem 1.5rem; border: 1px dashed var(--border); border-radius: var(--radius);
  background: rgba(28,30,34,0.5); }
.gfi-empty .t { color: var(--text); font-weight: 600; font-size: 1rem; }
.gfi-empty .d { color: var(--muted); font-size: 0.88rem; margin: 0.35rem auto 0; max-width: 520px; }

/* ---------- preview documents ---------- */
.gfi-doc { color: var(--text); font-size: 0.88rem; line-height: 1.55; white-space: pre-wrap;
  font-family: inherit; margin: 0; }
.gfi-doc-h { color: var(--text); font-weight: 600; font-size: 0.92rem; margin: 0.9rem 0 0.3rem; }
.gfi-meta { display: grid; grid-template-columns: max-content 1fr; gap: 4px 14px; font-size: 0.84rem; }
.gfi-meta dt { color: var(--subtle); } .gfi-meta dd { color: var(--text); margin: 0; overflow-wrap: anywhere; }

/* ---------- sidebar ---------- */
.gfi-brand { display: flex; align-items: center; gap: 10px; padding: 0.15rem 0.25rem 0.2rem; }
.gfi-brand .mark { width: 30px; height: 30px; border-radius: 8px; background: var(--accent);
  display: flex; align-items: center; justify-content: center; flex: none; }
.gfi-brand .name { color: var(--text); font-weight: 650; font-size: 0.95rem; line-height: 1.15; }
.gfi-brand .ws { color: var(--subtle); font-size: 0.74rem; }
.gfi-side-label { color: var(--subtle); font-size: 0.7rem; font-weight: 600; letter-spacing: 0.06em;
  text-transform: uppercase; margin: 0.9rem 0.25rem 0.3rem; }
.gfi-side-foot { font-size: 0.78rem; color: var(--muted); padding: 0 0.25rem; }
.gfi-side-foot .r { display: flex; justify-content: space-between; align-items: center; padding: 3px 0; }
[data-testid="stSidebar"] [data-testid="stPageLink"] a {
  border-radius: 8px; padding: 0.32rem 0.6rem; margin: 1px 0;
  transition: background-color 150ms ease, color 150ms ease; }
[data-testid="stSidebar"] [data-testid="stPageLink"] a span { color: var(--muted); }
@media (hover: hover) and (pointer: fine) {
  [data-testid="stSidebar"] [data-testid="stPageLink"] a:hover { background: var(--surface-2); }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a:hover span { color: var(--text); }
}
/* active page: app.py wraps the current page's link in a container keyed "navon_<page>" */
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] { background: transparent !important; }
[data-testid="stSidebar"] div[class*="st-key-navon_"] a[data-testid="stPageLink-NavLink"] {
  background: var(--accent-soft) !important; box-shadow: inset 2px 0 0 var(--accent); }
[data-testid="stSidebar"] div[class*="st-key-navon_"] a span { color: var(--text) !important; font-weight: 600; }
[data-testid="stSidebar"] div[class*="st-key-nav"] { gap: 0; }
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] > div[class*="st-key-nav"] { margin-top: -0.6rem; }

/* ---------- interaction ---------- */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {
  transition: transform 160ms var(--ease-out), background-color 150ms ease, border-color 150ms ease; }
.stButton > button:active, .stDownloadButton > button:active, .stFormSubmitButton > button:active {
  transform: scale(0.97); }
[data-testid="stExpander"] details { border-color: var(--border) !important; border-radius: var(--radius) !important;
  background: var(--surface); }
[data-testid="stVerticalBlockBorderWrapper"] { border-radius: var(--radius); }
div[data-testid="stTabs"] button p { font-size: 0.9rem; }
@media (prefers-reduced-motion: reduce) {
  * { transition: none !important; }
  .stButton > button:active { transform: none; }
}
</style>
"""


def inject_css() -> None:
    st.markdown(_CSS % TOKENS, unsafe_allow_html=True)


def plotly_layout(fig, height: int = 300, legend: bool = True):
    """Apply the dashboard look to a Plotly figure (transparent, muted grid, Inter)."""
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=8, b=44 if legend else 8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color=TOKENS["muted"], size=12),
        hoverlabel=dict(bgcolor=TOKENS["surface_2"], bordercolor=TOKENS["border"],
                        font=dict(color=TOKENS["text"], family="Inter, sans-serif")),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="top", y=-0.04, xanchor="center", x=0.5,
                    font=dict(color=TOKENS["muted"])),
    )
    fig.update_xaxes(gridcolor=TOKENS["border_soft"], zerolinecolor=TOKENS["border"], linecolor=TOKENS["border"],
                     tickfont=dict(color=TOKENS["subtle"]))
    fig.update_yaxes(gridcolor=TOKENS["border_soft"], zerolinecolor=TOKENS["border"], linecolor=TOKENS["border"],
                     tickfont=dict(color=TOKENS["muted"]))
    return fig
