"""Streamlit front end for the three airline ML case studies.

Run:  streamlit run app.py
"""
import streamlit as st

st.set_page_config(page_title="Airline ML case studies", page_icon="✈️", layout="wide")

from ui.common import STEPS, artifacts_ready  # noqa: E402

if not artifacts_ready():
    st.warning("Models not trained yet. Run `python run_all.py` first (about 2 minutes).")
    if st.button("Train all three now"):
        with st.spinner("Generating data and training models…"):
            import run_all
            run_all.main()
        st.rerun()
    st.stop()

from ui import p1_page, p2_page, p3_page  # noqa: E402

PAGES = {
    "Overview: the answer structure": None,
    "1 · No-shows → overbooking": p1_page.render,
    "2 · Upgrade & ancillary offers": p2_page.render,
    "3 · Call-centre demand in disruption": p3_page.render,
}
choice = st.sidebar.radio("Case", list(PAGES))
st.sidebar.markdown("---")
st.sidebar.markdown("**Every answer, same order:**\n\n" + "\n".join(f"- {s}" for s in STEPS))
st.sidebar.caption("All data is synthetic, generated with known ground truth. Numbers are illustrative.")

if PAGES[choice]:
    PAGES[choice]()
else:
    st.title("How would you build X for an airline?")
    st.markdown("Use one structure every time. Each case in the sidebar is built end-to-end along it, with real code behind every tab.")
    cols = st.columns(6)
    blurbs = [
        ("Decision", "Which decision changes, who makes it, how often, at what granularity. The model serves the decision."),
        ("Metric & baseline", "One business metric in £ or service terms, guardrails, and what's done today. Beat the baseline or don't ship."),
        ("Data", "Sources, the grain of a row, what's known *at decision time*, the label, and a time-based split."),
        ("Model", "Simplest model that could work first, then the decision layer that turns predictions into actions."),
        ("Tool (UI)", "Who uses it, what they see, how they override it, and how the overrides feed back."),
        ("Monitoring & retirement", "Inputs, predictions, outcomes. Pre-agreed thresholds to retrain, fall back, or retire."),
    ]
    for c, s, (title, txt) in zip(cols, STEPS, blurbs):
        with c:
            st.markdown(f"#### {s.split(' · ')[0]}\n**{title}**\n\n{txt}")
    st.markdown("---")
    st.markdown("### Two-minute answers")
    st.markdown("""
| | Decision | Metric (baseline) | Data | Model | UI | Monitor / retire |
|---|---|---|---|---|---|---|
| **No-shows** | Authorisation level per flight-cabin | £ spoilage + denied-boarding cost (route-average no-show rate) | PNR, loyalty, schedule, DCS label | GBM P(no-show) → Poisson-binomial → cost-minimising k | RM analyst: recommended level, risk, override with reason | Calibration per flight, PSI on channel/fare mix, A/B vs holdout flights |
| **Offers** | Which one card to show in the app | Margin/session net of displacement (current waterfall rule) | Impressions + propensity, PNR, loyalty, inventory | GBM P(accept\\|offer) × margin, guardrails; bandit v2 | Customer card + commercial console | Take-rate calibration, IPS on exploration slice, 5% permanent holdout |
| **Call centre** | Agents per hour for next 6–48h | % disrupted hours meeting SL per £ (same hour last week) | ACD calls + OCC cancellations at announcement time | GBM Poisson + quantiles → Erlang C | WFM duty manager: event view + what-if cancellations | Bias on disrupted hours, coverage, structural breaks |
""")
    st.markdown("### Things that impress in these interviews")
    st.markdown("""
- **Say the decision before the model.** "The model doesn't set the level; the optimiser does, using the model's probabilities."
- **Separate the model metric from the business metric**, and explain why they can disagree (no-shows average out across a cabin; acceptance isn't incrementality).
- **Use a time-based split and only features available at decision time** (check-in status, cancellation *announcement* time).
- **Name the feedback loop**: an offer model that only logs its own choices stops learning, so keep an exploration slice.
- **Pre-agree retirement**: "If it doesn't beat the holdout for 8 weeks, we switch it off." This shows you own the outcome, not just the model.
""")
