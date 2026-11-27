from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from offers import data as d
from offers.model import score_all_offers
from streamlit_ui.common import COLORS, answer_box, case_tabs, gbp, load, status_pill, style


def render():
    r = load("offers", "results.joblib")
    clf = load("offers", "model.joblib")
    ev = r["evals"].set_index("policy")
    rule, ml = ev.loc["Current rule"], ev.loc["ML: max expected margin"]
    lift = ml.true_margin_per_session / rule.true_margin_per_session - 1

    st.title("Offer Recommender")
    st.caption("Chooses the one upgrade or extra to show each customer in the app, weighing likelihood to buy against profit.")
    t1, t2, t3, t4, t5, t6 = case_tabs()

    # ------------------------------------------------------------------ 1
    with t1:
        answer_box(
            "The decision is **which single offer card to show** a customer when they open Manage My Booking: "
            "extra-legroom seat, bag, lounge, Fast Track, or a paid upgrade, or nothing. One slot means "
            "every choice has an opportunity cost. Upgrades also carry a **displacement cost**: a premium "
            "seat given away cheaply may be one we could have sold at full fare."
        )
        st.markdown("""
**Who decides today:** a fixed list of rules: no seat chosen, offer a seat; saver fare, offer a bag; and so on.

**What we change:** a per-customer, per-moment choice of the offer with the highest **expected margin**
= P(accept) × margin, subject to eligibility and guardrails.

**Constraints to state up front**
- Eligibility: no lounge offer to Silver/Gold or Club passengers, no bag offer when bags are included.
- Upgrades only when premium-cabin load factor makes the displacement cost low.
- Frequency caps and no "dark patterns": the customer must still be able to manage their booking.
""")
        cat = pd.DataFrame([{"offer": d.LABELS[o], "price short-haul £": d.price(o, "short"), "price long-haul £": d.price(o, "long")}
                            for o in d.OFFERS])
        st.dataframe(cat, hide_index=True)

    # ------------------------------------------------------------------ 2
    with t2:
        answer_box(
            "The north-star is **incremental ancillary margin per app session**, net of upgrade displacement. "
            "Guardrails: take rate, so customers aren't shown things they don't want; complaints and app rating; "
            "and premium-cabin yield. The baseline is the current rule, measured on a holdout."
        )
        c = st.columns(4)
        c[0].metric("Margin / session: current rule", f"£{rule.true_margin_per_session:.2f}")
        c[1].metric("Margin / session: ML policy", f"£{ml.true_margin_per_session:.2f}", delta=f"{lift:+.0%}")
        c[2].metric("Take rate: rule", f"{rule.true_accept_rate:.1%}")
        c[3].metric("Take rate: ML", f"{ml.true_accept_rate:.1%}", delta=f"{(ml.true_accept_rate - rule.true_accept_rate) * 100:+.1f}pp")
        st.markdown("**Offline policy evaluation on logged test sessions**")
        show = r["evals"].rename(columns={"ips": "IPS estimate £", "snips": "SNIPS estimate £", "matches": "logged matches",
                                          "true_margin_per_session": "true £/session", "true_accept_rate": "true take rate"})
        st.dataframe(show.style.format({"IPS estimate £": "{:.2f}", "SNIPS estimate £": "{:.2f}", "true £/session": "{:.2f}",
                                        "true take rate": "{:.1%}"}), hide_index=True)
        st.markdown("""
**Why IPS:** we only see the outcome of the offer that was *shown*. Because 20% of sessions show a random
eligible offer and every impression logs its probability, we can re-weight the logs to estimate how a new
policy *would* have done, before any live test. Here the IPS estimate lands close to the true value, which
only a simulator can tell us.

**Trap to name:** *acceptance ≠ incrementality.* Someone who buys a bag in the app might have bought it
at the airport anyway. The final readout should be an A/B test against a holdout, measuring total
ancillary spend per customer, not offer clicks.
""")
        st.caption("'Highest-margin offer' always shows the most profitable eligible product. It beats the rule but "
                   "loses to ML because it ignores who is likely to buy.")

    # ------------------------------------------------------------------ 3
    with t3:
        answer_box(
            "One row per offer impression: customer and trip context at the moment of the session, the offer "
            "and price shown, the **logging propensity**, and whether it was bought within the session. "
            "Sources: PNR, Executive Club, app analytics events, the ancillary order system, and "
            "inventory (premium-cabin load factor) for displacement."
        )
        st.markdown(f"""
| Source | Fields |
|---|---|
| PNR | haul, cabin, fare family (are bags included?), party size, Saturday-night stay, lead time, days to departure, seat already chosen |
| Executive Club | tier, past 12-month ancillary spend |
| App analytics | device, session timestamp, impression, click, purchase |
| Inventory / RM | premium-cabin load factor and fare (for displacement cost) |
| Offer log | offer shown, price, **propensity** (needed for unbiased evaluation) |

**Split:** first 9 months train ({r['n']['train']:,} sessions), last 3 months test ({r['n']['test']:,}).
**Feedback-loop warning:** if we only log what the model chooses, we stop learning about the offers it
never shows. Keep an exploration slice (here 20%; in production, 5–10%).
""")
        st.dataframe(r["sample_rows"].head(15), hide_index=True)

    # ------------------------------------------------------------------ 4
    with t4:
        answer_box(
            "One gradient-boosted classifier for P(accept | customer, offer, price), with the offer as a "
            "feature so it shares strength across products. The policy layer multiplies by margin net of "
            "displacement and applies the guardrails. A natural v2 is a contextual bandit that keeps "
            "exploring on its own."
        )
        c = st.columns(2)
        c[0].metric("AUC (all offers)", f"{r['overall']['auc']:.3f}")
        c[1].metric("Calibration error", f"{r['overall']['ece']:.4f}")
        po = r["per_offer"].rename(columns={"accept_rate": "actual take rate", "predicted": "predicted", "avg_margin_if_sold": "avg margin £"})
        st.dataframe(po.style.format({"actual take rate": "{:.2%}", "predicted": "{:.2%}", "auc": "{:.3f}", "avg margin £": "{:.0f}"}), hide_index=True)
        mix = r["mix"].copy()
        mix.index = [d.LABELS.get(i, i) for i in mix.index]
        fig = go.Figure()
        for col, colr in zip(mix.columns, ["#9aa3ad", "#d5d8dc", "#f0b27a", COLORS["model"]]):
            fig.add_trace(go.Bar(name=col, x=mix.index, y=mix[col], marker_color=colr))
        fig.update_yaxes(tickformat=".0%")
        st.plotly_chart(style(fig, title="Which offers each policy shows", barmode="group"))
        st.markdown("""
**What the model learned that the rule can't express**
- Families of three or more on saver fares get a bag offer. Couples on leisure trips with high past spend get a Premium Economy upgrade.
- Club upgrades for high-spend Gold/Silver members, but **only when the premium cabin isn't filling up**:
  displacement turns the margin negative above about 85% load factor.
- Fast Track barely appears: low price, low margin. The rule showed it to 20% of sessions.
""")

    # ------------------------------------------------------------------ 5
    with t5:
        answer_box(
            "Two users. The **customer** sees one clean card with a plain reason. The **commercial / "
            "digital team** sees the scores behind it and the guardrails, and can pause an offer type."
        )
        left, right = st.columns([2, 3])
        with left:
            st.markdown("**Build a customer**")
            haul = st.radio("Haul", ["long", "short"], horizontal=True)
            cabin = st.selectbox("Cabin booked", ["M", "W", "J"] if haul == "long" else ["M", "J"],
                                 format_func=lambda c: {"M": "Economy", "W": "Premium Economy", "J": "Business"}[c])
            fare = st.selectbox("Fare family", ["saver", "standard", "flex"] if cabin == "M" else ["standard", "flex"])
            tier = st.selectbox("Executive Club tier", ["none", "blue", "bronze", "silver", "gold"], index=1)
            party = st.slider("Party size", 1, 4, 2)
            sat = st.toggle("Saturday-night stay (leisure signal)", value=True)
            has_seat = st.toggle("Already chose a seat", value=False)
            dtd = st.slider("Days to departure", 0, 29, 5)
            spend = st.slider("Ancillary spend, last 12 months £", 0, 800, 120, step=10)
            lf = st.slider("Premium-cabin load factor (from RM)", 0.3, 1.0, 0.75, 0.01)
        cust = pd.DataFrame([{
            "tier": tier, "haul": haul, "cabin": cabin, "fare_family": fare, "party_size": party,
            "sat_night_stay": int(sat), "lead_days": 60, "days_to_departure": dtd, "has_seat": int(has_seat),
            "bags_included": int(fare != "saver"), "past_ancillary_spend": spend, "device": "ios",
            "premium_load_factor": lf,
        }])
        cust = d.set_categories(cust)
        P, M, E = score_all_offers(clf, cust)
        tab = pd.DataFrame({"offer": [d.LABELS[o] for o in d.OFFERS], "key": d.OFFERS, "eligible": E[0],
                            "P(accept)": P[0], "margin £": M[0], "expected £": P[0] * M[0]})
        tab["status"] = np.where(~tab.eligible, "not eligible", np.where(tab["margin £"] <= 0, "blocked: displacement", "candidate"))
        cand = tab[tab.status == "candidate"].sort_values("expected £", ascending=False)
        with right:
            if len(cand):
                top = cand.iloc[0]
                price = d.price(top.key, haul)
                reason = d.offer_reason(top.key)
                st.markdown(f"""
<div style="max-width:360px;border-radius:18px;padding:18px 20px;background:linear-gradient(135deg,#0b2341,#1f5fbf);color:white;
box-shadow:0 6px 18px rgba(0,0,0,.18);font-family:system-ui;margin-bottom:12px">
<div style="font-size:12px;opacity:.75;letter-spacing:.08em">YOUR {('LONG-HAUL' if haul == 'long' else 'EUROPE')} TRIP</div>
<div style="font-size:22px;font-weight:650;margin:6px 0 4px">{top.offer}</div>
<div style="font-size:14px;opacity:.9">{reason}</div>
<div style="display:flex;justify-content:space-between;align-items:center;margin-top:16px">
<span style="font-size:20px;font-weight:600">£{price:,.0f}</span>
<span style="background:white;color:#0b2341;border-radius:999px;padding:6px 16px;font-weight:600">Add</span></div></div>
""", unsafe_allow_html=True)
                st.caption("Mock app card: what the customer sees.")
            else:
                st.info("No eligible offer: show no card.")
            st.markdown("**What the commercial team sees**")
            st.dataframe(tab.drop(columns=["key", "eligible"]).sort_values("expected £", ascending=False)
                         .style.format({"P(accept)": "{:.1%}", "margin £": "{:.0f}", "expected £": "{:.2f}"}), hide_index=True)
            st.caption("Try: long-haul Economy, Gold, high spend, then drag the load factor past 0.9 and watch the Business upgrade get blocked.")

    # ------------------------------------------------------------------ 6
    with t6:
        answer_box(
            "Monitor take rate against prediction per offer weekly, input drift, and, above all, "
            "**margin per session against a permanent 5% holdout** on the old rule. Retire if the "
            "holdout catches up, and retrain whenever the catalogue or prices change."
        )
        w = r["weekly"]
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=w.week, y=w.actual, name="actual take rate", line=dict(color=COLORS["actual"], width=3)))
        fig.add_trace(go.Scatter(x=w.week, y=w.predicted, name="predicted", line=dict(color=COLORS["model"])))
        fig.update_yaxes(tickformat=".1%")
        c1, c2 = st.columns([3, 2])
        c1.plotly_chart(style(fig, title="Weekly take rate: predicted vs actual (test period)"))
        with c2:
            st.markdown("**Input drift (PSI, train vs test)**")
            st.dataframe(r["drift"], hide_index=True)
        gap = float((w.actual - w.predicted).abs().tail(4).mean())
        crit = pd.DataFrame([
            {"check": "Take-rate calibration, last 4 weeks", "threshold": "|gap| > 0.5pp, then retrain", "now": f"{gap * 100:.2f}pp", "status": status_pill(gap <= 0.005)},
            {"check": "Margin/session vs 5% holdout", "threshold": "lift < 0 for 4 weeks, then retire to rule", "now": f"{lift:+.0%} (offline)", "status": status_pill(lift > 0)},
            {"check": "Offer catalogue or price change", "threshold": "any change, then retrain + re-run IPS", "now": "none", "status": "OK"},
            {"check": "Exploration slice health", "threshold": "every offer ≥ 1k impressions/week", "now": "ok", "status": "OK"},
            {"check": "Premium yield (displacement)", "threshold": "J/W yield drop > 2%, then tighten LF cap", "now": "track", "status": "n/a"},
            {"check": "Complaints / app rating", "threshold": "significant drop, then pause", "now": "track", "status": "n/a"},
        ])
        st.dataframe(crit, hide_index=True)

