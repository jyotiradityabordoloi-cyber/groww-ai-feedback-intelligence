"""Design tokens and global CSS for the Streamlit UI (teal fintech dashboard).

Motion follows a crisp-dashboard rule set: colour/background transitions on hover (gated
behind real hover devices), a 0.97 press scale on buttons, a short ease-out entrance for
the tutorial card only, and all motion disabled under prefers-reduced-motion.
"""
from __future__ import annotations

import streamlit as st

TOKENS = {
    "bg": "#0B1217",
    "surface": "#111B21",
    "surface_2": "#16232B",
    "border": "#1F2D36",
    "border_soft": "#1A262E",
    "text": "#E8EEF0",
    "muted": "#9AA8B1",
    "subtle": "#6B7A84",
    "accent": "#1FC9A0",
    "accent_strong": "#14B08B",
    "accent_soft": "rgba(31,201,160,0.13)",
    "blue": "#5AB7F0",
    "green": "#2FD08A",
    "amber": "#F2C14E",
    "red": "#F26B5B",
    "gray": "#8794A0",
}

FONT_TEXT = "'Funnel Sans', system-ui, sans-serif"
FONT_DISPLAY = "'Funnel Display', system-ui, sans-serif"

SENTIMENT_COLORS = {"positive": TOKENS["green"], "neutral": TOKENS["amber"], "negative": TOKENS["red"]}

_CSS = """
<style>
:root {
  --bg: %(bg)s; --surface: %(surface)s; --surface-2: %(surface_2)s; --border: %(border)s;
  --border-soft: %(border_soft)s; --text: %(text)s; --muted: %(muted)s; --subtle: %(subtle)s;
  --accent: %(accent)s; --accent-strong: %(accent_strong)s; --accent-soft: %(accent_soft)s;
  --blue: %(blue)s; --green: %(green)s; --amber: %(amber)s; --red: %(red)s; --gray: %(gray)s;
  --font-display: 'Funnel Display', system-ui, sans-serif;
  --font-mono: 'DM Mono', ui-monospace, Menlo, Consolas, monospace;
  --ease-out: cubic-bezier(0.23, 1, 0.32, 1);
  --radius: 8px;
}

/* ---------- layout ---------- */
.block-container { padding-top: 1.8rem; padding-bottom: 4rem; max-width: 1360px; }
header[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { min-width: 268px !important; max-width: 268px !important; }
[data-testid="stSidebarHeader"] { padding-bottom: 0; height: 1rem; }
[data-testid="stSidebarUserContent"] { padding-top: 0.25rem; }
hr { border-color: var(--border-soft) !important; margin: 0.75rem 0 !important; }
.tnum { font-variant-numeric: tabular-nums; }
.gfi-icon { font-family: 'Material Symbols Rounded'; font-weight: normal; font-style: normal; font-size: 20px;
  line-height: 1; letter-spacing: normal; text-transform: none; display: inline-block; white-space: nowrap;
  -webkit-font-feature-settings: 'liga'; font-feature-settings: 'liga'; -webkit-font-smoothing: antialiased; }

/* ---------- typography ---------- */
h1, h2, h3 { font-family: var(--font-display); font-weight: 500; letter-spacing: -0.025em; }
.gfi-eyebrow { color: var(--subtle); font-size: 0.8rem; font-weight: 500; margin-bottom: 0.3rem; }
.gfi-title { color: var(--text); font-family: var(--font-display); font-size: 1.9rem; font-weight: 500; letter-spacing: -0.03em; line-height: 1.1; margin: 0; }
.gfi-subtitle { color: var(--muted); font-size: 0.95rem; margin-top: 0.3rem; }
.gfi-ph { display: flex; align-items: center; gap: 14px; }
.gfi-ph .tile { width: 52px; height: 52px; border-radius: 8px; flex: none; display: flex; align-items: center;
  justify-content: center; background: var(--accent-soft); border: 1px solid rgba(31,201,160,0.3); color: var(--accent); }
.gfi-ph .tile .gfi-icon { font-size: 28px; }
.gfi-section { margin: 1.2rem 0 0.6rem; }
.gfi-section h3 { font-size: 1.02rem; font-weight: 650; color: var(--text); margin: 0; padding: 0; }
.gfi-section p { color: var(--muted); font-size: 0.86rem; margin: 0.2rem 0 0; }
.gfi-card-title { display: flex; align-items: center; gap: 6px; color: var(--text); font-weight: 650; font-size: 1rem; }
.gfi-card-title .gfi-icon { font-size: 17px; color: var(--subtle); }
.gfi-muted { color: var(--muted); }
.gfi-subtle { color: var(--subtle); font-size: 0.82rem; }
.gfi-mono { font-family: var(--font-mono); font-size: 0.8rem; }

/* ---------- cards ---------- */
.gfi-card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 1rem 1.1rem; }
.gfi-card + .gfi-card { margin-top: 0.75rem; }
div[class*="st-key-card_"] { background: var(--surface); border-radius: var(--radius); }
/* KPI card: a size container, so its inner layout follows the card's width, not the window's. */
.gfi-kpi { container-type: inline-size; min-height: 118px; padding: 0.95rem 0.9rem; max-width: 100%%;
  box-sizing: border-box; overflow: hidden; }
/* Long unbroken tokens (URLs, IDs, patterns) may break rather than push their container wider. */
.gfi-banner, .gfi-doc, .gfi-quote, .gfi-meta dd, .gfi-answer, .gfi-card p { overflow-wrap: anywhere; min-width: 0; }
.gfi-banner > div { min-width: 0; }
.gfi-kpi .kin { display: flex; align-items: flex-start; gap: 12px; }
.gfi-kpi .ico { width: 42px; height: 42px; border-radius: 50%%; flex: none; display: flex; align-items: center;
  justify-content: center; }
.gfi-kpi .ico .gfi-icon { font-size: 22px; }
.gfi-kpi .body { min-width: 0; flex: 1; }
.gfi-kpi-value { color: var(--text); font-family: var(--font-display); letter-spacing: -0.02em; font-size: clamp(1.25rem, 12cqi, 1.6rem); font-weight: 700; line-height: 1.15;
  font-variant-numeric: tabular-nums; white-space: nowrap; }
.gfi-kpi-label { color: var(--muted); font-size: 0.82rem; font-weight: 500; line-height: 1.3; margin-top: 3px;
  overflow-wrap: anywhere; }
.gfi-kpi-sub { color: var(--subtle); font-size: 0.8rem; margin-top: 0.3rem;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
@container (max-width: 200px) {
  /* stretch, not flex-start: the text block must take the card's width so long subtitles ellipsize */
  .gfi-kpi .kin { flex-direction: column; align-items: stretch; gap: 8px; }
  .gfi-kpi .ico { align-self: flex-start; }
  .gfi-kpi .ico { width: 36px; height: 36px; }
  .gfi-kpi .ico .gfi-icon { font-size: 19px; }
}
.tone-teal .ico { background: rgba(31,201,160,0.14); color: var(--accent); }
.tone-blue .ico { background: rgba(90,183,240,0.14); color: var(--blue); }
.tone-green .ico { background: rgba(47,208,138,0.14); color: var(--green); }
.tone-amber .ico { background: rgba(242,193,78,0.14); color: var(--amber); }
.tone-red .ico { background: rgba(242,107,91,0.14); color: var(--red); }
.gfi-delta { display: inline-flex; align-items: center; gap: 3px; margin-top: 6px; padding: 1px 8px; border-radius: 6px;
  font-size: 0.76rem; font-weight: 600; white-space: nowrap; }
.gfi-delta.up { color: var(--green); background: rgba(47,208,138,0.12); }
.gfi-delta.down { color: var(--red); background: rgba(242,107,91,0.12); }
.gfi-delta.flat { color: var(--muted); background: rgba(135,148,160,0.12); }

/* ---------- pills / chips ---------- */
.gfi-pill { display: inline-flex; align-items: center; gap: 6px; padding: 2px 9px; border-radius: 999px;
  font-size: 0.76rem; font-weight: 500; line-height: 1.6; white-space: nowrap; border: 1px solid transparent; }
.gfi-pill::before { content: ""; width: 6px; height: 6px; border-radius: 50%%; background: currentColor; }
.gfi-pill.nodot::before { display: none; }
.gfi-pill.tone-green { color: var(--green); background: rgba(47,208,138,0.12); }
.gfi-pill.tone-amber { color: var(--amber); background: rgba(242,193,78,0.12); }
.gfi-pill.tone-red { color: var(--red); background: rgba(242,107,91,0.13); }
.gfi-pill.tone-blue { color: var(--blue); background: rgba(90,183,240,0.12); }
.gfi-pill.tone-gray { color: var(--muted); background: rgba(135,148,160,0.12); }
.gfi-pill.tone-accent, .gfi-pill.tone-teal { color: var(--accent); background: var(--accent-soft); }
.gfi-chip { display: inline-block; padding: 1px 8px; margin: 0 4px 4px 0; border-radius: 6px;
  background: var(--surface-2); border: 1px solid var(--border-soft); color: var(--muted); font-size: 0.76rem; }
.gfi-tchip { display: inline-block; padding: 4px 10px; border-radius: 8px; font-size: 0.78rem; line-height: 1.3;
  background: rgba(90,183,240,0.14); color: #CFE6F8; border: 1px solid rgba(90,183,240,0.28); }
.gfi-tchip.none { background: var(--surface-2); color: var(--subtle); border-color: var(--border); }
.gfi-stars { color: var(--amber); letter-spacing: 1px; font-size: 1rem; white-space: nowrap; }
.gfi-stars .off { color: #3B4A54; }

/* ---------- banner ---------- */
.gfi-banner { display: flex; gap: 12px; align-items: flex-start; border-radius: var(--radius);
  padding: 0.85rem 1rem; border: 1px solid; margin-bottom: 0.6rem; }
.gfi-banner .t { font-weight: 600; color: var(--text); font-size: 0.92rem; }
.gfi-banner .d { color: var(--muted); font-size: 0.86rem; margin-top: 2px; }
.gfi-banner.tone-amber { background: rgba(242,193,78,0.06); border-color: rgba(242,193,78,0.35); }
.gfi-banner.tone-red { background: rgba(242,107,91,0.07); border-color: rgba(242,107,91,0.35); }
.gfi-banner.tone-blue { background: rgba(90,183,240,0.06); border-color: rgba(90,183,240,0.3); }
.gfi-banner.tone-green { background: rgba(47,208,138,0.06); border-color: rgba(47,208,138,0.3); }
.gfi-banner .ico { width: 8px; height: 8px; border-radius: 50%%; margin-top: 7px; flex: none; }
.gfi-banner.tone-amber .ico { background: var(--amber); } .gfi-banner.tone-red .ico { background: var(--red); }
.gfi-banner.tone-blue .ico { background: var(--blue); } .gfi-banner.tone-green .ico { background: var(--green); }

/* ---------- AI insight hero ---------- */
div.st-key-hero_insight { position: relative; overflow: hidden; border-radius: 8px;
  border: 1px solid rgba(31,201,160,0.38);
  background: radial-gradient(120%% 160%% at 100%% 100%%, rgba(31,201,160,0.22) 0%%, rgba(31,201,160,0.0) 45%%),
              linear-gradient(100deg, rgba(31,201,160,0.10) 0%%, rgba(17,27,33,0.92) 55%%);
  padding: 0.9rem 1.1rem !important; }
.gfi-hero { display: flex; align-items: center; gap: 16px; }
/* The banner's action column keeps its natural width, so "Explore with AI" never truncates. */
div.st-key-hero_insight div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:last-child {
  flex: 0 0 auto !important; width: auto !important; min-width: 172px; }
div.st-key-hero_insight div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:first-child {
  flex: 1 1 0 !important; min-width: 0; }
.gfi-hero .spark { color: var(--accent); flex: none; }
.gfi-hero .spark .gfi-icon { font-size: 38px; }
.gfi-hero .tag { flex: none; padding: 6px 14px; border-radius: 10px; background: rgba(31,201,160,0.16);
  color: var(--accent); font-weight: 650; font-size: 0.98rem; }
.gfi-hero .t { color: var(--text); font-weight: 650; font-size: 1.05rem; line-height: 1.35; }
.gfi-hero .d { color: var(--muted); font-size: 0.92rem; margin-top: 3px; }

/* ---------- sentiment legend ---------- */
/* Legend: label on one line, value under it, so it fits beside a small donut without clipping. */
.gfi-sleg { display: grid; grid-template-columns: 11px minmax(0, 1fr); gap: 12px 10px; align-items: start;
  font-size: 0.9rem; }
.gfi-sleg .dot { width: 11px; height: 11px; border-radius: 50%%; margin-top: 5px; }
.gfi-sleg .n { color: var(--text); font-weight: 500; line-height: 1.35; }
.gfi-sleg .v { color: var(--muted); font-size: 0.84rem; font-variant-numeric: tabular-nums; white-space: nowrap; }

/* ---------- assistant ---------- */
.gfi-asst-head { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; }
.gfi-asst-head .gfi-icon { color: var(--accent); font-size: 24px; }
.gfi-asst-head .n { font-weight: 650; color: var(--text); font-size: 1rem; white-space: nowrap; }
div[class*="st-key-asstq_"] button { width: 100%%; justify-content: space-between; align-items: center; gap: 10px;
  text-align: left; background: var(--surface-2); border: 1px solid var(--border); padding: 0.6rem 0.85rem;
  min-height: 0; color: var(--text) !important; }
div[class*="st-key-asstq_"] button > div { flex: 1; min-width: 0; }
div[class*="st-key-asstq_"] button p { text-align: left; font-size: 0.88rem; line-height: 1.4; color: var(--text);
  white-space: normal; }
@media (hover: hover) and (pointer: fine) {
  div[class*="st-key-asstq_"] button:hover { border-color: rgba(31,201,160,0.6); }
}
div[class*="st-key-asstq_on"] button { border-color: var(--accent); background: rgba(31,201,160,0.08); }
.gfi-answer { background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px; padding: 0.8rem 0.9rem;
  font-size: 0.88rem; color: var(--text); }

/* ---------- review list ---------- */
.gfi-rv-head { color: var(--text); font-weight: 600; font-size: 0.86rem; }
div[class*="st-key-rvrow_"] { border-top: 1px solid var(--border-soft); padding: 0.55rem 0.2rem; }
div[class*="st-key-rvrow_"] button { background: transparent; border: none; color: var(--muted); padding: 0.2rem;
  min-width: 30px; justify-content: center; }
.gfi-rv-text { color: var(--text); font-size: 0.9rem; line-height: 1.45; }
.gfi-rv-date { color: var(--muted); font-size: 0.88rem; white-space: nowrap; }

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
.gfi-tl li.done .dot { background: var(--green); border-color: var(--green); }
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
  background: rgba(17,27,33,0.5); }
.gfi-empty .t { color: var(--text); font-weight: 600; font-size: 1rem; }
.gfi-empty .d { color: var(--muted); font-size: 0.88rem; margin: 0.35rem auto 0; max-width: 520px; }

/* ---------- preview documents ---------- */
.gfi-doc { color: var(--text); font-size: 0.88rem; line-height: 1.55; white-space: pre-wrap;
  font-family: inherit; margin: 0; }
.gfi-doc-h { color: var(--text); font-weight: 600; font-size: 0.92rem; margin: 0.9rem 0 0.3rem; }
.gfi-meta { display: grid; grid-template-columns: max-content 1fr; gap: 4px 14px; font-size: 0.84rem; }
.gfi-meta dt { color: var(--subtle); } .gfi-meta dd { color: var(--text); margin: 0; overflow-wrap: anywhere; }

/* ---------- sidebar ---------- */
.gfi-brand { display: flex; align-items: center; gap: 12px; padding: 0.2rem 0.25rem 0.4rem; }
/* the ring mark, as on the landing page */
.gfi-brand .mark { width: 34px; height: 34px; border-radius: 50%%; flex: none; box-sizing: border-box;
  border: 6px solid var(--accent); }
.gfi-brand .name { color: var(--text); font-family: var(--font-display); font-weight: 500; font-size: 1.05rem;
  letter-spacing: -0.02em; line-height: 1.15; }
.gfi-brand .ws { color: var(--subtle); font-size: 0.75rem; margin-top: 2px; }
.gfi-side-label { color: var(--subtle); font-size: 0.7rem; font-weight: 600; letter-spacing: 0.06em;
  text-transform: uppercase; margin: 0.9rem 0.25rem 0.3rem; }
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] { background: transparent !important;
  border-radius: 10px; padding: 0.5rem 0.75rem; margin: 1px 0; transition: background-color 150ms ease; }
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] span { color: #C9D3D8; font-size: 0.95rem; }
@media (hover: hover) and (pointer: fine) {
  [data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover { background: var(--surface-2) !important; }
}
/* active page: app.py wraps the current page's link in a container keyed "navon_<page>" */
[data-testid="stSidebar"] div[class*="st-key-navon_"] a[data-testid="stPageLink-NavLink"] {
  background: rgba(31,201,160,0.12) !important; box-shadow: inset 3px 0 0 var(--accent); }
[data-testid="stSidebar"] div[class*="st-key-navon_"] a span { color: var(--accent) !important; font-weight: 600; }
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] > div[class*="st-key-nav"] { margin-top: -0.65rem; }
/* pending-approval badge on the Approval Center link */
[data-testid="stSidebar"] div[class*="_approval_pending"] a[data-testid="stPageLink-NavLink"]::after {
  content: "1"; margin-left: 8px; min-width: 20px; height: 20px; padding: 0 6px;
  border-radius: 999px; background: var(--accent); color: #062019; font-size: 0.75rem; font-weight: 700;
  display: inline-flex; align-items: center; justify-content: center; }
.gfi-sys { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 0.8rem 0.9rem; }
.gfi-sys .h { color: var(--text); font-weight: 650; font-size: 0.92rem; margin-bottom: 0.45rem; }
.gfi-sys .r { display: flex; justify-content: space-between; align-items: center; padding: 5px 0; font-size: 0.88rem;
  color: #C9D3D8; }
.gfi-sys .r .k { display: inline-flex; align-items: center; gap: 7px; }
.gfi-sys .r .k .gfi-icon { font-size: 16px; color: var(--muted); }

/* ---------- tabs ---------- */
div[data-testid="stTabs"] [data-baseweb="tab-list"] { gap: 8px; border-bottom: 1px solid var(--border); }
div[data-testid="stTabs"] button[role="tab"] { padding: 0.5rem 0.9rem; }
div[data-testid="stTabs"] button[role="tab"] p { font-size: 0.95rem; }
div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] { background: rgba(31,201,160,0.10);
  border-radius: 10px 10px 0 0; }

/* ---------- responsive layout: container queries on the page's own sections ----------
   Sections react to the width they actually get (sidebar, browser zoom and display scaling all
   change it), not to the window width. Streamlit columns otherwise only stack below 640px. */
div.st-key-ri_kpis, div.st-key-ri_body, div.st-key-ri_charts, div.st-key-hero_insight,
div.st-key-card_ri_sent, div.st-key-ov_kpis { container-type: inline-size; }
div.st-key-card_ri_sent, div.st-key-card_ri_themes { min-height: 340px; }
@container (max-width: 720px) {
  div.st-key-ri_body > div > div[data-testid="stHorizontalBlock"],
  div.st-key-ri_body div[data-testid="stHorizontalBlock"]:has(> div[data-testid="stColumn"] div.st-key-card_ri_asst) {
    flex-wrap: wrap; row-gap: 1rem; }
  div.st-key-ri_body div[data-testid="stHorizontalBlock"]:has(> div[data-testid="stColumn"] div.st-key-card_ri_asst) > div[data-testid="stColumn"] {
    flex: 1 1 100%% !important; width: 100%% !important; min-width: 100%% !important; }
}
@container (max-width: 720px) {
  div.st-key-ri_charts div[data-testid="stHorizontalBlock"]:has(div.st-key-card_ri_themes) { flex-wrap: wrap; row-gap: 1rem; }
  div.st-key-ri_charts div[data-testid="stHorizontalBlock"]:has(div.st-key-card_ri_themes) > div[data-testid="stColumn"] {
    flex: 1 1 100%% !important; width: 100%% !important; min-width: 100%% !important; }
}
@container (max-width: 760px) {
  div.st-key-ri_kpis div[data-testid="stHorizontalBlock"], div.st-key-ov_kpis div[data-testid="stHorizontalBlock"] {
    flex-wrap: wrap; row-gap: 0.75rem; }
  div.st-key-ri_kpis div[data-testid="stColumn"], div.st-key-ov_kpis div[data-testid="stColumn"] {
    flex: 1 1 calc(33.3%% - 1rem) !important; min-width: calc(33.3%% - 1rem) !important; }
}
@container (max-width: 560px) {
  div.st-key-ri_kpis div[data-testid="stColumn"], div.st-key-ov_kpis div[data-testid="stColumn"] {
    flex: 1 1 calc(50%% - 1rem) !important; min-width: calc(50%% - 1rem) !important; }
}
@container (max-width: 760px) {
  div.st-key-hero_insight div[data-testid="stHorizontalBlock"] { flex-wrap: wrap; row-gap: 0.6rem; }
  div.st-key-hero_insight div[data-testid="stColumn"] { flex: 1 1 100%% !important; min-width: 100%% !important; }
  .gfi-hero { flex-wrap: wrap; }
}
/* Review list: a size container. Narrow lists switch each row to a stacked card. */
div.st-key-card_rv_list, div.st-key-rv_filters { container-type: inline-size; }
.gfi-tchip { overflow-wrap: normal; word-break: normal; hyphens: none; }
.gfi-rv-head { white-space: nowrap; }
div[class*="st-key-rvrow_"] .gfi-pill, .gfi-rv-date { white-space: nowrap; }
div[class*="st-key-rvrow_"] [data-testid="stColumn"] { min-width: 0; }
@container (max-width: 780px) {
  div.st-key-rv_head { display: none; }
  div[class*="st-key-rvrow_"] [data-testid="stHorizontalBlock"] { flex-wrap: wrap; column-gap: 14px; row-gap: 8px;
    align-items: center; }
  div[class*="st-key-rvrow_"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    flex: 0 0 auto !important; width: auto !important; min-width: 0 !important; }
  div[class*="st-key-rvrow_"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child {
    flex: 1 1 100%% !important; width: 100%% !important; }
  div[class*="st-key-rvrow_"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child { margin-left: auto; }
  div[class*="st-key-rvrow_"] .gfi-tchip { white-space: nowrap; }
}
@container (max-width: 860px) {
  div.st-key-rv_filters [data-testid="stHorizontalBlock"] { flex-wrap: wrap; row-gap: 0.5rem; }
  div.st-key-rv_filters [data-testid="stColumn"] { flex: 1 1 calc(50%% - 1rem) !important; min-width: calc(50%% - 1rem) !important; }
  div.st-key-rv_filters [data-testid="stColumn"]:first-child { flex: 1 1 100%% !important; min-width: 100%% !important; }
}

/* Sentiment card: put the legend under the donut when the card is narrow. */
@container (max-width: 360px) {
  div.st-key-card_ri_sent div[data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
  div.st-key-card_ri_sent div[data-testid="stColumn"] { flex: 1 1 100%% !important; min-width: 100%% !important; }
  .gfi-sleg { grid-template-columns: 11px minmax(0, 1fr) 11px minmax(0, 1fr) 11px minmax(0, 1fr); gap: 6px 8px; }
}

/* ---------- onboarding tutorial ---------- */
div.st-key-tour_card { position: fixed; right: 28px; bottom: 28px; width: 380px; z-index: 999990;
  background: var(--surface); border: 1px solid rgba(31,201,160,0.45); border-radius: 8px;
  padding: 1.1rem 1.15rem 0.9rem !important; box-shadow: 0 18px 48px rgba(0,0,0,0.55);
  animation: gfi-in 220ms var(--ease-out); }
@media (max-width: 640px) { div.st-key-tour_card { left: 12px; right: 12px; bottom: 12px; width: auto; } }
.gfi-tour-step { color: var(--accent); font-size: 0.78rem; font-weight: 650; letter-spacing: 0.04em; }
.gfi-tour-t { color: var(--text); font-family: var(--font-display); font-weight: 700; font-size: 1.12rem; margin: 0.25rem 0 0.35rem; }
.gfi-tour-d { color: var(--muted); font-size: 0.92rem; line-height: 1.5; }
.gfi-dots { display: flex; gap: 6px; margin: 0.8rem 0 0.2rem; }
.gfi-dots span { width: 22px; height: 4px; border-radius: 4px; background: var(--border); }
.gfi-dots span.on { background: var(--accent); }
.gfi-welcome li { margin: 0.35rem 0; color: var(--text); }
.gfi-welcome .gfi-icon { color: var(--accent); font-size: 18px; vertical-align: -4px; margin-right: 8px; }
@keyframes gfi-in { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
@keyframes gfi-glow { 0%%, 100%% { box-shadow: 0 0 0 3px rgba(31,201,160,0.9), 0 0 0 9px rgba(31,201,160,0.18); }
  50%% { box-shadow: 0 0 0 3px rgba(31,201,160,0.9), 0 0 0 14px rgba(31,201,160,0.08); } }

/* ---------- interaction ---------- */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {
  transition: transform 160ms var(--ease-out), background-color 150ms ease, border-color 150ms ease; }
.stButton > button:active, .stDownloadButton > button:active, .stFormSubmitButton > button:active {
  transform: scale(0.97); }
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primaryFormSubmit"] {
  background: linear-gradient(180deg, #23D3A9, #15B48D); border: none; color: #04221A; font-weight: 650; }
[data-testid="stExpander"] details { border-color: var(--border) !important; border-radius: var(--radius) !important;
  background: var(--surface); }
@media (prefers-reduced-motion: reduce) {
  * { transition: none !important; animation: none !important; }
  .stButton > button:active { transform: none; }
}
</style>
"""

# Highlight CSS per tutorial target (container keys). Kept here so all styling is in one place.
TOUR_TARGET_CSS = """
<style>
%(selectors)s {
  position: relative; z-index: 5; border-radius: 8px; outline: none;
  box-shadow: 0 0 0 3px rgba(31,201,160,0.9), 0 0 0 9px rgba(31,201,160,0.18);
  animation: gfi-glow 1.6s ease-in-out 2; }
</style>
"""


def inject_css() -> None:
    st.markdown(_CSS % TOKENS, unsafe_allow_html=True)


def highlight(keys: list[str]) -> None:
    """Glow-outline the containers with these Streamlit keys (tutorial spotlight)."""
    if keys:
        sel = ", ".join(f"div.st-key-{k}" for k in keys)
        st.markdown(TOUR_TARGET_CSS % {"selectors": sel}, unsafe_allow_html=True)


def plotly_layout(fig, height: int = 300, legend: bool = True):
    """Apply the dashboard look to a Plotly figure (transparent, muted grid, Funnel Sans)."""
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=8, b=44 if legend else 8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT_TEXT, color=TOKENS["muted"], size=12),
        hoverlabel=dict(bgcolor=TOKENS["surface_2"], bordercolor=TOKENS["border"],
                        font=dict(color=TOKENS["text"], family=FONT_TEXT)),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="top", y=-0.04, xanchor="center", x=0.5,
                    font=dict(color=TOKENS["muted"])),
    )
    fig.update_xaxes(gridcolor=TOKENS["border_soft"], zerolinecolor=TOKENS["border"], linecolor=TOKENS["border"],
                     tickfont=dict(color=TOKENS["subtle"]))
    fig.update_yaxes(gridcolor=TOKENS["border_soft"], zerolinecolor=TOKENS["border"], linecolor=TOKENS["border"],
                     tickfont=dict(color=TOKENS["muted"]))
    return fig
