from __future__ import annotations

from pathlib import Path

import joblib
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts"

STEPS = [
    "1. Decision",
    "2. Metric and baseline",
    "3. Data",
    "4. Model",
    "5. Tool",
    "6. Monitoring",
]

COLORS = {"baseline": "#9aa3ad", "model": "#1f5fbf", "actual": "#e8590c", "band": "rgba(31,95,191,0.15)",
          "bad": "#c0392b", "good": "#1e8449", "warn": "#d68910"}


@st.cache_resource(show_spinner=False)
def load(project: str, name: str):
    return joblib.load(ART / project / name)


def artifacts_ready() -> bool:
    return all((ART / p / "results.joblib").exists() for p in ("overbooking", "offers", "call_centre"))


def case_tabs():
    return st.tabs(STEPS)


def answer_box(text: str):
    """The one-paragraph spoken answer for this step."""
    st.info(text)


def style(fig: go.Figure, height: int = 360, **kw) -> go.Figure:
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=-0.18),
                      template="plotly_white", **kw)
    return fig


def status_pill(ok: bool, warn: bool = False) -> str:
    if ok:
        return "OK"
    return "WATCH" if warn else "ACTION"


def gbp(x: float) -> str:
    return f"£{x:,.0f}"
