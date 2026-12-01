"""Plotly charts built from real run data only."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from ui.theme import SENTIMENT_COLORS, TOKENS, plotly_layout


def sentiment_donut(dist: dict[str, int], height: int = 270):
    labels = [k for k in ("positive", "neutral", "negative")]
    values = [int(dist.get(k, 0)) for k in labels]
    total = sum(values)
    fig = go.Figure(go.Pie(
        labels=[l.title() for l in labels], values=values, hole=0.68, sort=False,
        marker=dict(colors=[SENTIMENT_COLORS[l] for l in labels], line=dict(color=TOKENS["bg"], width=2)),
        textinfo="none", hovertemplate="%{label}: %{value} (%{percent})<extra></extra>",
    ))
    fig.add_annotation(text=f"<b>{total:,}</b><br><span style='font-size:11px'>reviews</span>", showarrow=False,
                       font=dict(color=TOKENS["text"], size=18, family="Inter, sans-serif"))
    return plotly_layout(fig, height=height)


def wrap_label(text: str, width: int = 26) -> str:
    """Break only at spaces with <br>, so unwrap_label() recovers the exact original text."""
    import textwrap

    return "<br>".join(textwrap.wrap(text, width=width, break_long_words=False, break_on_hyphens=False)) or text


def unwrap_label(label: str) -> str:
    return label.replace("<br>", " ")


def theme_bars(themes: list[dict], height: int | None = None, highlight: str | None = None):
    df = pd.DataFrame([{"theme": t["name"], "label": wrap_label(t["name"]), "reviews": t["review_count"],
                        "priority": t["priority_score"], "pct": t["percentage"]} for t in themes]).iloc[::-1]
    colors = [TOKENS["accent"] if (highlight is None or n == highlight) else TOKENS["surface_2"] for n in df["theme"]]
    fig = go.Figure(go.Bar(
        x=df["reviews"], y=df["label"], orientation="h", marker=dict(color=colors, line=dict(width=0)),
        customdata=df[["priority", "pct"]].values, text=df["reviews"], textposition="outside",
        textfont=dict(color=TOKENS["muted"]), cliponaxis=False,
        hovertemplate="%{y}<br>%{x} reviews (%{customdata[1]}%)<br>Priority %{customdata[0]}<extra></extra>",
    ))
    fig = plotly_layout(fig, height=height or max(180, 52 * len(df) + 30), legend=False)
    fig.update_xaxes(showgrid=False, showticklabels=False, zeroline=False)
    fig.update_yaxes(showgrid=False, ticksuffix="  ", automargin=True, showticklabels=True,
                     tickfont=dict(color=TOKENS["text"], size=12))
    # Explicit left margin: Plotly's automargin under-measures two-line (<br>) tick labels.
    fig.update_layout(bargap=0.38, clickmode="event+select", dragmode=False,
                      margin=dict(l=176, r=36, t=8, b=8))
    fig.update_yaxes(automargin=False)
    return fig


def rating_bars(df: pd.DataFrame, height: int = 220):
    counts = df["rating"].value_counts().reindex([1, 2, 3, 4, 5], fill_value=0)
    palette = [TOKENS["red"], TOKENS["red"], TOKENS["gray"], TOKENS["green"], TOKENS["green"]]
    fig = go.Figure(go.Bar(x=[f"{i}★" for i in counts.index], y=counts.values, marker=dict(color=palette),
                           hovertemplate="%{x}: %{y} reviews<extra></extra>"))
    fig = plotly_layout(fig, height=height, legend=False)
    fig.update_yaxes(showgrid=True)
    fig.update_layout(bargap=0.35)
    return fig


def daily_volume(df: pd.DataFrame, height: int = 220):
    g = df.groupby(["review_date", "sentiment"]).size().unstack(fill_value=0).sort_index()
    fig = go.Figure()
    for s in ("negative", "neutral", "positive"):
        if s in g.columns:
            fig.add_trace(go.Bar(x=g.index, y=g[s], name=s.title(), marker=dict(color=SENTIMENT_COLORS[s]),
                                 hovertemplate="%{x}: %{y}<extra>" + s + "</extra>"))
    fig = plotly_layout(fig, height=height)
    fig.update_layout(barmode="stack", bargap=0.25)
    return fig
