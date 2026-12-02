"""Plotly charts built from real run data only."""
from __future__ import annotations

import textwrap
from html import unescape as _html_unescape

import pandas as pd
import plotly.graph_objects as go

from ui.components import esc
from ui.theme import FONT_DISPLAY, SENTIMENT_COLORS, TOKENS, plotly_layout


def sentiment_donut(dist: dict[str, int], height: int = 230, legend: bool = False):
    labels = ["positive", "neutral", "negative"]
    values = [int(dist.get(k, 0)) for k in labels]
    total = sum(values)
    fig = go.Figure(go.Pie(
        labels=[l.title() for l in labels], values=values, hole=0.66, sort=False, direction="clockwise",
        rotation=0, marker=dict(colors=[SENTIMENT_COLORS[l] for l in labels], line=dict(color=TOKENS["surface"], width=2)),
        textinfo="none", hovertemplate="%{label}: %{value} (%{percent})<extra></extra>",
    ))
    fig.add_annotation(text=f"<b>{total:,}</b><br><span style='font-size:13px'>Reviews</span>", showarrow=False,
                       font=dict(color=TOKENS["text"], size=22, family=FONT_DISPLAY))
    fig = plotly_layout(fig, height=height, legend=legend)
    fig.update_layout(margin=dict(l=4, r=4, t=4, b=4))
    return fig


def sentiment_legend_html(dist: dict[str, int]) -> str:
    total = sum(int(dist.get(k, 0)) for k in ("positive", "neutral", "negative")) or 1
    rows = "".join(
        f'<span class="dot" style="background:{SENTIMENT_COLORS[k]}"></span><div><div class="n">{k.title()}</div>'
        f'<div class="v">{100 * int(dist.get(k, 0)) / total:.1f}% · {int(dist.get(k, 0)):,}</div></div>'
        for k in ("positive", "neutral", "negative"))
    return f'<div class="gfi-sleg">{rows}</div>'


def wrap_label(text: str, width: int = 20) -> str:
    """Break only at spaces with <br>, so unwrap_label() recovers the exact original text."""
    return "<br>".join(textwrap.wrap(text, width=width, break_long_words=False, break_on_hyphens=False)) or text


def unwrap_label(label: str) -> str:
    return label.replace("<br>", " ")


def theme_bars(themes: list[dict], height: int | None = None, highlight: str | None = None):
    df = pd.DataFrame([{"theme": t["name"], "label": wrap_label(esc(t["name"]), 20), "reviews": t["review_count"],
                        "priority": t["priority_score"], "pct": t["percentage"]} for t in themes]).iloc[::-1]
    # Margins sized from the content: left = longest wrapped label line, right = "98 (9.8%)" value text.
    longest = max((len(_html_unescape(line)) for lab in df["label"] for line in lab.split("<br>")), default=10)
    left = int(min(170, max(80, 6.6 * longest + 18)))
    right = int(max(64, 7.2 * max(len(f"{r} ({p}%)") for r, p in zip(df["reviews"], df["pct"])) + 10))
    colors = [TOKENS["accent"] if (highlight is None or n == highlight) else "#1D3A37" for n in df["theme"]]
    xmax = max(10, int(df["reviews"].max() * 1.05))
    fig = go.Figure(go.Bar(
        x=df["reviews"], y=df["label"], orientation="h", marker=dict(color=colors, line=dict(width=0)),
        customdata=df[["priority", "pct"]].values,
        text=[f"{r} ({p}%)" for r, p in zip(df["reviews"], df["pct"])], textposition="outside",
        textfont=dict(color=TOKENS["text"], size=12), cliponaxis=False,
        hovertemplate="%{y}<br>%{x} reviews (%{customdata[1]}%)<br>Analytical priority %{customdata[0]}<extra></extra>",
    ))
    fig = plotly_layout(fig, height=height or max(200, 56 * len(df) + 60), legend=False)
    fig.update_xaxes(range=[0, xmax], showgrid=False, zeroline=False, showline=True, ticks="outside",
                     tickfont=dict(color=TOKENS["muted"], size=11),
                     title=dict(text="Number of reviews", font=dict(color=TOKENS["muted"], size=12)))
    fig.update_yaxes(showgrid=False, ticksuffix="  ", automargin=False, showticklabels=True,
                     tickfont=dict(color=TOKENS["text"], size=12))
    # Explicit left margin: Plotly's automargin under-measures two-line (<br>) tick labels.
    fig.update_layout(bargap=0.42, clickmode="event+select", dragmode=False,
                      margin=dict(l=left, r=right, t=4, b=44))
    return fig


def rating_bars(df: pd.DataFrame, height: int = 220):
    counts = df["rating"].value_counts().reindex([1, 2, 3, 4, 5], fill_value=0)
    palette = [TOKENS["red"], TOKENS["red"], TOKENS["amber"], TOKENS["green"], TOKENS["green"]]
    fig = go.Figure(go.Bar(x=[f"{i}★" for i in counts.index], y=counts.values, marker=dict(color=palette),
                           hovertemplate="%{x}: %{y} reviews<extra></extra>"))
    fig = plotly_layout(fig, height=height, legend=False)
    fig.update_layout(bargap=0.35)
    return fig
