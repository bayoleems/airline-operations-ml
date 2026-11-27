from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from call_centre import data as d
from call_centre.model import (COST_PER_AGENT_HOUR, DISRUPTED_MIN, SHRINKAGE, SL_SECONDS, SL_TARGET,
                                 agents_required, predict)
from call_centre.whatif import scenario
from streamlit_ui.common import COLORS, answer_box, case_tabs, gbp, load, status_pill, style


def render():
    r = load("call_centre", "results.joblib")
    models = load("call_centre", "models.joblib")
    series = load("call_centre", "series.joblib")
    a = r["acc_test"]
    stf = r["staffing"].set_index("policy")

    st.title("Call Centre Staffing Forecast")
    st.caption("Forecasts call volumes when flights are disrupted, and says how many agents to put on the phones each hour.")
    t1, t2, t3, t4, t5, t6 = case_tabs()

    # ------------------------------------------------------------------ 1
    with t1:
        answer_box(
            "The decision is **how many agents to have on the phones each hour for the next 6–48 hours**: "
            "whether to call in overtime, activate the outsourced partner's surge capacity, cancel training, "
            "or switch on an IVR message and callback. When Ops Control cancels flights, call demand jumps "
            "within hours. A forecast that only knows last week misses that completely."
        )
        st.markdown("""
**Who decides:** the Workforce Management (WFM) team / duty manager, every few hours during disruption,
plus the daily roster call for tomorrow.

**Levers and lead times**
| Lever | Lead time | Cost |
|---|---|---|
| Cancel training / meetings (lower shrinkage) | minutes | low |
| Overtime for existing agents | 2–6 h | 1.5× rate |
| Outsourced partner surge | 12–24 h | contracted premium |
| IVR deflection to app self-service rebooking | minutes | lower experience |

**Why it matters:** on a big disruption day, unanswered calls become complaints, social media
escalation and compensation claims, at the moment customers most need help.
""")

    # ------------------------------------------------------------------ 2
    with t2:
        answer_box(
            "Forecast metric: **WAPE on disrupted hours** (that's where the money is), with prediction-interval "
            "coverage because we staff to a quantile. Business metric: **% of hours meeting service level** "
            "(80% answered in 60s) and calls waiting too long, per £ of agent cost. Baseline: same hour last week."
        )
        c = st.columns(4)
        c[0].metric("WAPE all hours: baseline", f"{a['wape_baseline']:.1%}")
        c[1].metric("WAPE all hours: model", f"{a['wape_model']:.1%}", delta=f"{(a['wape_model'] - a['wape_baseline']) * 100:.1f}pp", delta_color="inverse")
        c[2].metric("WAPE disrupted hours: baseline", f"{a['wape_baseline_disrupted']:.1%}")
        c[3].metric("WAPE disrupted hours: model", f"{a['wape_model_disrupted']:.1%}", delta=f"{(a['wape_model_disrupted'] - a['wape_baseline_disrupted']) * 100:.1f}pp", delta_color="inverse")
        st.markdown(f"**Staffing simulation, test period** (Erlang C, {SL_TARGET:.0%} in {SL_SECONDS}s, {SHRINKAGE:.0%} shrinkage, £{COST_PER_AGENT_HOUR:.0f}/agent-hour)")
        sdf = r["staffing"].rename(columns={"agent_hours": "rostered agent-hours", "cost_gbp": "cost £", "hours_meeting_SL_%": "% hours SL met",
                                            "disrupted_hours_meeting_SL_%": "% disrupted hours SL met",
                                            "calls_waiting_over_60s": "calls waiting >60s", "calls_waiting_over_60s_disrupted": "…of which in disruption"})
        st.dataframe(sdf.style.format({"rostered agent-hours": "{:,.0f}", "cost £": "£{:,.0f}", "% hours SL met": "{:.0f}%",
                                       "% disrupted hours SL met": "{:.0f}%", "calls waiting >60s": "{:,.0f}", "…of which in disruption": "{:,.0f}"}), hide_index=True)
        b, p50, p90 = stf.loc["Baseline (last week)"], stf.loc["Model P50"], stf.loc["Model P90"]
        st.markdown(f"""
**How to read this**
- Staffing to the **baseline** meets service level in only **{b['disrupted_hours_meeting_SL_%']:.0f}%** of disrupted hours.
- Staffing to the **model's P50** fixes the *bias* during disruption ({p50['disrupted_hours_meeting_SL_%']:.0f}%) for almost the same cost.
- Staffing to the **P90** meets SL in {p90['hours_meeting_SL_%']:.0f}% of hours for +{(p90['cost_gbp'] / b['cost_gbp'] - 1):.0%} cost.
  **Which quantile to staff to is a business choice** (cost vs service).
""")

    # ------------------------------------------------------------------ 3
    with t3:
        answer_box(
            "Hourly series of inbound calls (from the telephony ACD) joined to the **operational plan**: "
            "scheduled passengers, and **passengers on cancelled flights, timestamped when the cancellation "
            "was announced**. That one join is the most important feature. Plus calendar, bank holidays, "
            "and handle time per hour."
        )
        st.markdown(f"""
| Source | Fields | Note |
|---|---|---|
| Telephony / ACD | calls offered, handled, abandoned, handle time per hour | target = calls *offered*, not handled (handled is capped by staffing) |
| Ops Control (OCC) | cancellations, pax affected, announcement time | feature must use *announcement* time to avoid leakage |
| Schedule | scheduled pax per day | captures growth and seasonality |
| Calendar | hour, weekday, month, bank holidays | |
| Event tags | IT outage, ATC strike, weather | IT outages take longer per call |

**Engineered features:** cancelled pax in the last 0–6h, 6–24h and 24–48h (calls lag cancellations and decay
over about two days), cancellations announced for the next 12h, last week's same hour, and **whether last week's
same hour was itself disrupted**, so the model knows when to ignore it.

**Split:** train to Feb 2026 ({r['n']['train']:,} hours), test Mar to mid-Sep 2026 ({r['n']['test']:,}),
live mid-Sep to Nov 2026 ({r['n']['live']:,}). {r['n']['events']} disruption events in total.
""")
        st.dataframe(r["sample_rows"][["ts", "calls", "aht_min", "scheduled_pax", "cancel_pax", "lag_168", "cancel_pax_0_6", "cancel_pax_6_24", "cancel_pax_24_48"]].iloc[100:115], hide_index=True)

    # ------------------------------------------------------------------ 4
    with t4:
        answer_box(
            "Gradient-boosted regressors with a Poisson loss for the expected calls, and quantile loss for "
            "P10/P90. The model learns the normal shape from calendar features and the surge from "
            "cancellation windows. Erlang C then converts calls and handle time into agents. I'd compare "
            "against seasonal naive and a simple 'normal + k × cancelled pax' regression first."
        )
        c = st.columns(3)
        c[0].metric("P10–P90 coverage (target 80%)", f"{a['p10_p90_coverage']:.0%}")
        c[1].metric("Disrupted share of test hours", f"{a['disrupted_share_of_hours']:.0%}")
        c[2].metric("Error reduction on disrupted hours", f"{1 - a['wape_model_disrupted'] / a['wape_baseline_disrupted']:.0%}")
        st.markdown(f"""
**Why the baseline breaks:** "same hour last week" is blind to *this* week's cancellations, and it
**replays last week's disruption** as if it would repeat. Both errors show up clearly in the event viewer
in tab 5.

**Erlang C in one line:** with λ calls/hour and handle time h, traffic A = λh/3600 Erlangs. Find the smallest
N agents whose probability of answering within {SL_SECONDS}s is at least {SL_TARGET:.0%}, then divide by (1 − shrinkage).

**Under-coverage ({a['p10_p90_coverage']:.0%} vs 80%)** means the interval is too narrow. Fix it with conformal
calibration on recent residuals before relying on the P90 for staffing.
""")

    # ------------------------------------------------------------------ 5
    with t5:
        answer_box(
            "The WFM duty manager gets two screens. **Event view:** the next 48h forecast with an uncertainty "
            "band and the agent gap per hour. **What-if:** when Ops Control is *about to* cancel flights, "
            "enter the passengers affected and see how many extra agents to call in, and when."
        )
        mode = st.radio("View", ["What-if: planned cancellations", "Replay a past disruption"], horizontal=True)
        if mode.startswith("What-if"):
            c = st.columns(4)
            day = c[0].date_input("Start date", value=dt.date(2026, 7, 6), min_value=dt.date(2026, 3, 5), max_value=dt.date(2026, 11, 25))
            hour = c[1].slider("Announcement hour", 0, 23, 8)
            pax = c[2].slider("Passengers on cancelled flights", 0, 60_000, 20_000, step=1000)
            spread = c[3].slider("Cancellations rolled out over (h)", 1, 12, 4)
            aht_mult = st.slider("Handle-time multiplier while disrupted (rebooking calls are longer)", 1.0, 2.0, 1.5, 0.1)
            t0 = pd.Timestamp(day) + pd.Timedelta(hours=hour)
            sc = scenario(series, models, t0, pax, spread, aht_mult=aht_mult)
            m = st.columns(4)
            m[0].metric("Extra calls expected (48h)", f"{(sc.calls_scenario - sc.calls_normal).sum():,.0f}")
            m[1].metric("Peak calls / hour", f"{sc.calls_scenario.max():,.0f}", delta=f"vs {sc.calls_normal.max():,.0f} normal", delta_color="off")
            m[2].metric("Peak extra agents needed", f"{sc.extra_agents.max():,.0f}")
            m[3].metric("Extra agent-hours (rostered)", f"{sc.extra_agents.sum() / (1 - SHRINKAGE):,.0f}",
                        delta=f"≈ {gbp(sc.extra_agents.sum() / (1 - SHRINKAGE) * COST_PER_AGENT_HOUR * 1.5)} at overtime", delta_color="off")
            c1, c2 = st.columns(2)
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=sc.ts, y=sc.p90_scenario, name="P90 with cancellations", line=dict(color=COLORS["model"], dash="dot")))
            fig.add_trace(go.Scatter(x=sc.ts, y=sc.calls_scenario, name="forecast with cancellations", line=dict(color=COLORS["model"], width=3)))
            fig.add_trace(go.Scatter(x=sc.ts, y=sc.calls_normal, name="normal forecast", line=dict(color=COLORS["baseline"])))
            c1.plotly_chart(style(fig, title="Calls per hour, next 48h", yaxis_title="calls"))
            fig = go.Figure()
            fig.add_trace(go.Bar(x=sc.ts, y=sc.agents_normal, name="planned (normal)", marker_color=COLORS["baseline"]))
            fig.add_trace(go.Bar(x=sc.ts, y=sc.extra_agents, name="extra needed", marker_color=COLORS["bad"]))
            c2.plotly_chart(style(fig, title="Agents on phones per hour", barmode="stack", yaxis_title="agents"))
            first = sc[sc.extra_agents > 0]
            if len(first):
                st.success(f"Recommendation: call in overtime from **{first.ts.iloc[0]:%a %H:%M}**, peak gap of "
                           f"**{int(sc.extra_agents.max())} agents** around **{sc.loc[sc.extra_agents.idxmax(), 'ts']:%a %H:%M}**. "
                           f"Request partner surge if the gap lasts beyond 12h. Turn on the IVR message pointing to app self-rebooking.")
            st.dataframe(sc.assign(ts=sc.ts.dt.strftime("%a %d %b %H:00")).round(0), hide_index=True, height=240)
        else:
            ev = r["events"]
            ev["label"] = ev.start.dt.strftime("%d %b %Y, %H:00") + ", " + ev.type.str.replace("_", " ") + ", " + ev.cancelled_pax.map("{:,}".format) + " passengers affected"
            pick = st.selectbox("Disruption event", ev.label.tolist())
            e = ev[ev.label == pick].iloc[0]
            win = series[(series.ts >= e.start - pd.Timedelta(hours=24)) & (series.ts < e.start + pd.Timedelta(hours=72))].copy()
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=pd.concat([win.ts, win.ts[::-1]]), y=pd.concat([win.p90, win.p10[::-1]]), fill="toself",
                                     fillcolor=COLORS["band"], line=dict(width=0), name="model P10–P90"))
            fig.add_trace(go.Scatter(x=win.ts, y=win.calls, name="actual", line=dict(color=COLORS["actual"], width=3)))
            fig.add_trace(go.Scatter(x=win.ts, y=win.model, name="model", line=dict(color=COLORS["model"])))
            fig.add_trace(go.Scatter(x=win.ts, y=win.baseline, name="baseline (last week)", line=dict(color=COLORS["baseline"], dash="dot")))
            fig.add_trace(go.Bar(x=win.ts, y=win.cancel_pax / 20, name="cancelled pax ÷ 20", marker_color="rgba(192,57,43,0.35)"))
            fig.add_vline(x=e.start, line_dash="dash", line_color=COLORS["bad"])
            st.plotly_chart(style(fig, height=420, title="Calls per hour around the event"))
            aht_known = win.aht_min.shift(1).bfill().values
            need_actual = agents_required(win.calls.values, win.aht_min.values)
            need_base = agents_required(win.baseline.values, aht_known)
            need_model = agents_required(win.p90.values, aht_known)
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=win.ts, y=need_actual, name="needed (hindsight)", line=dict(color=COLORS["actual"], width=3)))
            fig.add_trace(go.Scatter(x=win.ts, y=need_model, name="staffed from model P90", line=dict(color=COLORS["model"])))
            fig.add_trace(go.Scatter(x=win.ts, y=need_base, name="staffed from baseline", line=dict(color=COLORS["baseline"], dash="dot")))
            st.plotly_chart(style(fig, title="Agents on phones", yaxis_title="agents"))
            short_b = np.maximum(need_actual - need_base, 0).sum()
            short_m = np.maximum(need_actual - need_model, 0).sum()
            st.caption(f"Agent-hours short over this window: baseline {short_b:,.0f}, model {short_m:,.0f}.")

    # ------------------------------------------------------------------ 6
    with t6:
        answer_box(
            "Track WAPE and bias **separately for disrupted hours** (they're rare and they matter most), "
            "interval coverage, and the service-level outcome. Watch for **structural breaks**: a new "
            "self-service rebooking flow, a new IVR, or a new partner changes calls per disrupted passenger, "
            "and the model will over-staff until it's retrained."
        )
        mon = r["monthly"]
        c1, c2 = st.columns(2)
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=mon.ym, y=mon.wape_baseline, name="baseline WAPE", line=dict(color=COLORS["baseline"], dash="dot")))
        fig.add_trace(go.Scatter(x=mon.ym, y=mon.wape_model, name="model WAPE", line=dict(color=COLORS["model"], width=3)))
        fig.update_yaxes(tickformat=".0%")
        c1.plotly_chart(style(fig, title="Monthly WAPE (all hours)"))
        fig = go.Figure(go.Bar(x=mon.ym, y=mon.bias_pct_disrupted,
                               marker_color=[COLORS["bad"] if abs(v) > 10 else COLORS["model"] for v in mon.bias_pct_disrupted.fillna(0)]))
        fig.add_hrect(y0=-10, y1=10, fillcolor="#d5f5e3", opacity=0.4, line_width=0)
        fig.add_vrect(x0="2026-08", x1="2026-11", fillcolor="#f5b7b1", opacity=0.2, line_width=0,
                      annotation_text="self-service rebooking launched", annotation_position="top left")
        c2.plotly_chart(style(fig, title="Forecast bias on disrupted hours (%)", yaxis_title="over(+)/under(−) forecast %"))
        al = r["acc_live"]
        last_bias = mon.bias_pct_disrupted.dropna().iloc[-1]
        crit = pd.DataFrame([
            {"check": "Bias on disrupted hours (per event)", "threshold": "|bias| > 10% on 2 events, then retrain", "now": f"{last_bias:+.0f}%", "status": status_pill(abs(last_bias) <= 10)},
            {"check": "WAPE on disrupted hours vs baseline", "threshold": "model worse than baseline, then fall back to rule", "now": f"{al['wape_model_disrupted']:.1%} vs {al['wape_baseline_disrupted']:.1%}",
             "status": status_pill(al["wape_model_disrupted"] < al["wape_baseline_disrupted"])},
            {"check": "WAPE all hours", "threshold": "> 8% for 4 weeks, then retrain", "now": f"{al['wape_model']:.1%}", "status": status_pill(al["wape_model"] <= 0.08)},
            {"check": "P10–P90 coverage", "threshold": "outside 70–90%, then recalibrate", "now": f"{al['p10_p90_coverage']:.0%}", "status": status_pill(0.7 <= al["p10_p90_coverage"] <= 0.9)},
            {"check": "Service level achieved", "threshold": "< 70% of disrupted hours, then review", "now": "track", "status": "n/a"},
            {"check": "Process change (IVR, app, partner)", "threshold": "any, then retrain on post-change data, shadow-run 2 weeks", "now": "self-service launched 15 Sep", "status": "ACTION"},
        ])
        st.dataframe(crit, hide_index=True)
        st.warning("Diagnosis: after app self-rebooking launched, fewer disrupted passengers phone in. The model now **over-forecasts "
                   "disruption surges**, and on disrupted hours it's worse than the naive baseline. Action: retrain with a "
                   "post-launch indicator (or reweight recent events), keep the baseline as fallback, and shadow-run before switching back.", icon="⚠️")
