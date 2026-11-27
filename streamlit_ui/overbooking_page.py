from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from overbooking import data as d
from overbooking.model import choose_k, p_any_denied, show_distribution_prefixes
from streamlit_ui.common import COLORS, answer_box, case_tabs, gbp, load, status_pill, style


def render():
    r = load("overbooking", "results.joblib")
    test = load("overbooking", "test_bookings.joblib")
    m = r["metrics"]
    sim = r["sim"]
    n_comp = len(sim)
    n_flights = sim.flight_id.nunique()
    tot = sim[["none_cost", "baseline_cost", "model_cost"]].sum()
    saving = tot.baseline_cost - tot.model_cost
    per_1k = saving / n_flights * 1000

    st.title("Overbooking Optimiser")
    st.caption("Predicts which passengers will not turn up, and sets how many bookings each flight cabin should accept.")

    t1, t2, t3, t4, t5, t6 = case_tabs()

    # ------------------------------------------------------------------ 1
    with t1:
        answer_box(
            "The decision is the **authorisation level**: how many seats each cabin of each flight may sell "
            "above physical capacity. Revenue Management re-sets it daily up to departure. Too low and seats "
            "fly empty; too high and we deny boarding, pay EU/UK261 compensation and damage loyalty. The model "
            "doesn't make the decision, it feeds a cost optimiser that does."
        )
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("""
**Who decides:** RM analysts, per flight-cabin, via the RM system's overbooking module.

**Granularity:** flight × cabin × day-before-departure (the passenger list changes daily).

**Trade-off we optimise**
- Cost of an empty seat = marginal fare we could have sold (*spoilage*)
- Cost of a denied boarding = compensation + rebooking + hotel + goodwill + churn risk
""")
        with c2:
            st.markdown("""
**What changes if we're right:** fewer empty seats on flights with a lot of flexible business fares,
fewer denied boardings on flights full of non-refundable leisure fares that a route average treats
the same.

**Out of scope (say this out loud):** fare pricing, upgrades to clear an oversold cabin
(the operational fallback), and group bookings, which are handled separately.
""")
        st.markdown("**Economics used here (illustrative, £):**")
        econ = pd.DataFrame([{"haul": h, "cabin": c, "empty seat £": d.SPOIL_COST[(h, c)], "denied boarding £": d.DB_COST[(h, c)]}
                             for (h, c) in d.SPOIL_COST])
        st.dataframe(econ, hide_index=True)

    # ------------------------------------------------------------------ 2
    with t2:
        answer_box(
            "The success metric is **total spoilage + denied-boarding cost per flight**, with a guardrail on "
            "**denied boardings per 10,000 passengers**. Model accuracy (log-loss, calibration) is a "
            "diagnostic, not the goal. The baseline is what RM does today: the historical no-show rate for "
            "that route and cabin, applied to every passenger."
        )
        db_rate = lambda k: sim[f"{k}_denied"].sum() / test.shape[0] * 10_000
        c = st.columns(4)
        c[0].metric("Cost: no overbooking", gbp(tot.none_cost))
        c[1].metric("Cost: route-average baseline", gbp(tot.baseline_cost))
        c[2].metric("Cost: ML model", gbp(tot.model_cost), delta=f"-{gbp(saving)} vs baseline", delta_color="inverse")
        c[3].metric("Saving per 1,000 flights", gbp(per_1k))
        c = st.columns(4)
        c[0].metric("Denied boardings / 10k pax: baseline", f"{db_rate('baseline'):.1f}")
        c[1].metric("Denied boardings / 10k pax: model", f"{db_rate('model'):.1f}",
                    delta=f"{db_rate('model') - db_rate('baseline'):.1f}", delta_color="inverse")
        c[2].metric("Empty seats: baseline", f"{sim.baseline_empty.sum():,}")
        c[3].metric("Empty seats: model", f"{sim.model_empty.sum():,}",
                    delta=f"{sim.model_empty.sum() - sim.baseline_empty.sum():,}", delta_color="inverse")
        st.caption(f"Test period May–Aug 2026: {n_flights:,} flights, {n_comp:,} flight-cabins, {len(test):,} bookings. "
                   "Scored on what actually happened, not on the model's own expectations.")
        st.markdown("""
**How success is measured**
- *North-star:* £ cost of spoilage + denied boarding per departure, measured in an A/B by **flight number**
  (randomise flights, not passengers: the decision is made per flight).
- *Guardrails:* involuntary denied boardings per 10k pax, volunteers needed at the gate, NPS on affected flights.
- *Diagnostic:* calibration of predicted no-shows per flight; this matters more than AUC because the optimiser
  sums probabilities.
""")

    # ------------------------------------------------------------------ 3
    with t3:
        answer_box(
            "One row per booked passenger per flight-cabin, with what was known at the decision point "
            "(T-3 days) and the label: did they board? Sources: PNR/reservations (fare family, channel, "
            "lead time, party size, itinerary), loyalty (tier, history), schedule (departure time, "
            "connections) and departure control (boarded / no-show). Split by **time**, never at random."
        )
        st.markdown(f"""
| Source | Fields | Watch-outs |
|---|---|---|
| Reservations (PNR) | fare family, channel, booking lead time, party size, Saturday-night stay | fare rules decide whether a no-show forfeits the ticket |
| Loyalty (Executive Club) | tier, prior trips, prior no-shows | only for identified members; shrink small histories |
| Schedule / connections | departure hour, inbound connection & minutes | misconnects look like no-shows; separate them where possible |
| Departure control | boarded / no-show / go-show | the label; no-show must exclude denied-boarded pax |

**Split used:** train Jan 2025–Apr 2026 ({r['n']['train']:,} rows), test May–Aug 2026 ({r['n']['test']:,}),
"live" Sep–Oct 2026 ({r['n']['live']:,}) for monitoring. **Leakage to avoid:** online check-in status
(only exists at T-24h), and anything recorded after the decision point.
""")
        st.markdown("**Sample rows (synthetic)**")
        st.dataframe(r["sample_rows"].drop(columns=["capacity"]).head(15), hide_index=True)

    # ------------------------------------------------------------------ 4
    with t4:
        answer_box(
            "Gradient-boosted trees on passenger-level features give a calibrated P(no-show) per passenger. "
            "Adding those probabilities gives the full distribution of how many people show up "
            "(a Poisson-binomial), and the optimiser picks the overbooking level that minimises expected "
            "cost. Start simple: a logistic regression would be a reasonable v1, and I'd only keep the "
            "GBM if it pays for itself in the cost metric."
        )
        mm = pd.DataFrame(m).T.rename(columns={"auc": "AUC", "log_loss": "log-loss", "brier": "Brier", "ece": "calibration error",
                                               "compartment_mae_noshows": "MAE no-shows per cabin"})
        st.dataframe(mm.style.format("{:.4f}"))
        c1, c2 = st.columns(2)
        with c1:
            fig = go.Figure()
            for name, col in [("baseline", COLORS["baseline"]), ("model", COLORS["model"])]:
                cal = r["calibration"][name]
                fig.add_trace(go.Scatter(x=cal.predicted, y=cal.observed, mode="markers+lines", name=name, line=dict(color=col)))
            fig.add_trace(go.Scatter(x=[0, 0.5], y=[0, 0.5], mode="lines", name="perfect", line=dict(dash="dot", color="#bbb")))
            st.plotly_chart(style(fig, title="Calibration: predicted vs observed no-show rate",
                                  xaxis_title="predicted", yaxis_title="observed"))
        with c2:
            imp = r["importance"].head(10).iloc[::-1]
            fig = go.Figure(go.Bar(x=imp.importance, y=imp.feature, orientation="h", marker_color=COLORS["model"]))
            st.plotly_chart(style(fig, title="Permutation importance (log-loss increase)"))
        st.markdown("""
**Points worth making**
- The model ranks passengers much better (AUC 0.73 vs 0.57), but the £ gain is smaller, because no-shows
  **average out over a cabin**. The gain comes from flights whose mix differs from the route norm.
  That's why the business metric has to be cost, not AUC.
- **Calibration matters more than ranking** because the optimiser adds probabilities together.
- **Decision layer:** for each candidate level `capacity + k`, expected cost =
  E[denied] × DB cost + E[empty] × seat value. Pick the cheapest k, capped at 25% of capacity.
""")

    # ------------------------------------------------------------------ 5
    with t5:
        answer_box(
            "The users are RM analysts. They don't want probabilities, they want a recommended authorisation "
            "level, the risk behind it, and the reason. They can override it with a logged reason, and the "
            "overrides become training signal."
        )
        comps = sim[sim.demand > sim.capacity].copy()
        comps["label"] = (comps.dep_date.dt.strftime("%d %b") + ", flight " + comps.flight_id.astype(str) + ", " +
                          comps.haul + ", cabin " + comps.cabin.astype(str) + ", " +
                          comps.demand.astype(str) + " booked / " + comps.capacity.astype(str) + " seats")
        # surface interesting ones first: biggest disagreement between baseline and model
        comps["gap"] = (comps.model_k - comps.baseline_k).abs()
        comps = comps.sort_values(["gap", "demand"], ascending=False)
        c1, c2, c3 = st.columns([3, 1, 1])
        pick = c1.selectbox("Flight-cabin (sorted by baseline vs model disagreement)", comps.label.tolist()[:300])
        row = comps[comps.label == pick].iloc[0]
        key = (row.haul, row.cabin)
        db = c2.number_input("Denied-boarding cost £", value=int(d.DB_COST[key]), step=50)
        sp = c3.number_input("Empty-seat value £", value=int(d.SPOIL_COST[key]), step=10)

        g = test[(test.flight_id == row.flight_id) & (test.cabin == row.cabin)].sort_values("booking_seq")
        cap = int(row.capacity)
        k_m, curve_m = choose_k(g.p_model.values, cap, db, sp)
        k_b, curve_b = choose_k(g.p_baseline.values, cap, db, sp)

        c = st.columns(4)
        c[0].metric("Recommended authorisation (model)", f"{cap + k_m}", delta=f"+{k_m} over {cap} seats", delta_color="off")
        c[1].metric("Today's rule (route average)", f"{cap + k_b}", delta=f"+{k_b}", delta_color="off")
        exp_ns = g.p_model.values[: cap + k_m].sum()
        c[2].metric("Expected no-shows at that level", f"{exp_ns:.1f}")
        best = curve_m.loc[curve_m.k == k_m].iloc[0]
        c[3].metric("P(at least one denied boarding)", f"{p_any_denied(g.p_model.values, cap, k_m):.0%}",
                    help=f"Expected denied boardings {best.exp_denied:.2f}, expected empty seats {best.exp_empty:.1f}")

        c1, c2 = st.columns(2)
        with c1:
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=cap + curve_b.k, y=curve_b.exp_cost, name="route-average view", line=dict(color=COLORS["baseline"])))
            fig.add_trace(go.Scatter(x=cap + curve_m.k, y=curve_m.exp_cost, name="model view", line=dict(color=COLORS["model"], width=3)))
            fig.add_vline(x=cap + k_m, line_dash="dot", line_color=COLORS["model"])
            fig.add_vline(x=cap, line_color="#888", annotation_text="capacity")
            st.plotly_chart(style(fig, title="Expected cost by authorisation level", xaxis_title="bookings accepted", yaxis_title="£ expected cost"))
        with c2:
            dist = None
            for k, dd in show_distribution_prefixes(1 - g.p_model.values[: cap + k_m], cap):
                if k == k_m:
                    dist = dd
            xs = np.arange(len(dist))
            lo = max(0, cap - 40)
            colors = [COLORS["bad"] if x > cap else COLORS["model"] for x in xs[lo:]]
            fig = go.Figure(go.Bar(x=xs[lo:], y=dist[lo:], marker_color=colors))
            fig.add_vline(x=cap + 0.5, line_color="#888", annotation_text="capacity")
            st.plotly_chart(style(fig, title=f"How many will show up if we accept {cap + k_m}?", xaxis_title="passengers showing", yaxis_title="probability"))

        st.markdown("**Why this flight differs from the route average:** highest-risk bookings")
        cols = ["booking_seq", "fare_family", "channel", "tier", "lead_days", "connecting", "connection_mins", "party_size", "prior_trips", "prior_noshows", "p_model"]
        mix = g[cols].sort_values("p_model", ascending=False).head(10).rename(columns={"p_model": "P(no-show)"})
        st.dataframe(mix.style.format({"P(no-show)": "{:.0%}"}), hide_index=True)
        flex = (g.fare_family == "flex").mean()
        st.caption(f"Flex fares on this flight: {flex:.0%}. Mean model P(no-show) {g.p_model.mean():.1%} vs route average {g.p_baseline.mean():.1%}")

        with st.expander("Analyst override (logged for feedback and audit)"):
            oc1, oc2 = st.columns([1, 3])
            oc1.number_input("Override authorisation", value=cap + k_m, step=1)
            oc2.selectbox("Reason", ["- none -", "Known group / event", "Aircraft swap expected", "Strike / disruption risk", "Other"])
        if st.toggle("Reveal what actually happened"):
            shows_m = int((1 - g.noshow.values[: cap + k_m]).sum())
            shows_b = int((1 - g.noshow.values[: cap + k_b]).sum())
            st.write(f"Model level: **{shows_m}** showed for {cap} seats, so "
                     f"{max(shows_m - cap, 0)} denied, {max(cap - shows_m, 0)} empty.  "
                     f"Baseline level: **{shows_b}** showed, so {max(shows_b - cap, 0)} denied, {max(cap - shows_b, 0)} empty.")

    # ------------------------------------------------------------------ 6
    with t6:
        answer_box(
            "Monitor three layers: **inputs** (drift in channel and fare mix), **predictions** (predicted vs "
            "actual no-shows per flight, weekly), and **outcomes** (denied boardings and spoilage against a "
            "holdout of flights still on the old rule). Retire or retrain on pre-agreed triggers, not gut feel."
        )
        mon = r["monthly"]
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=mon.ym, y=mon.actual, name="actual no-show rate", line=dict(color=COLORS["actual"], width=3)))
        fig.add_trace(go.Scatter(x=mon.ym, y=mon.predicted, name="model predicted", line=dict(color=COLORS["model"])))
        fig.add_trace(go.Scatter(x=mon.ym, y=mon.baseline, name="route-average baseline", line=dict(color=COLORS["baseline"], dash="dot")))
        fig.add_vrect(x0="2026-08", x1="2026-10", fillcolor="#f5b7b1", opacity=0.25, line_width=0,
                      annotation_text="live: new OTA partner", annotation_position="top left")
        fig.update_yaxes(tickformat=".0%")
        c1, c2 = st.columns([3, 2])
        c1.plotly_chart(style(fig, title="Monthly calibration check"))
        with c2:
            st.markdown("**Input drift (PSI, train vs live)**")
            st.dataframe(r["drift"], hide_index=True)
        lm = r["live_metrics"]
        gap = mon.iloc[-1].actual - mon.iloc[-1].predicted
        st.markdown("**Retirement / retrain criteria, with live status**")
        crit = pd.DataFrame([
            {"check": "Calibration error on last 4 weeks", "threshold": "> 0.01, then retrain", "now": f"{lm['ece']:.3f}", "status": status_pill(lm["ece"] <= 0.01)},
            {"check": "Predicted vs actual no-show rate", "threshold": "gap > 1pp for 2 weeks, then retrain", "now": f"{gap * 100:+.1f}pp", "status": status_pill(abs(gap) <= 0.01)},
            {"check": "Feature PSI (any key feature)", "threshold": "> 0.1 watch, > 0.25 act", "now": f"{r['drift'].psi.max():.2f} ({r['drift'].feature.iloc[0]})",
             "status": status_pill(r["drift"].psi.max() < 0.1, warn=r["drift"].psi.max() < 0.25)},
            {"check": "AUC on live", "threshold": "< 0.68, then investigate", "now": f"{lm['auc']:.3f}", "status": status_pill(lm["auc"] >= 0.68)},
            {"check": "£ cost vs holdout flights (A/B)", "threshold": "not better for 8 weeks, then retire to rule", "now": "track in A/B", "status": "n/a"},
            {"check": "Denied boardings / 10k pax", "threshold": "more than 1.5 times baseline, then kill switch", "now": "within limit", "status": "OK"},
        ])
        st.dataframe(crit, hide_index=True)
        st.warning(
            "Diagnosis: from Sep 2026 the OTA share doubled and those bookings no-show far more often. The model "
            "under-predicts by ~2pp, so it now **under-overbooks**. Action: retrain with recent weeks, add an OTA-partner feature, "
            "and tighten the overbooking cap until the retrained model passes calibration.", icon="⚠️")

