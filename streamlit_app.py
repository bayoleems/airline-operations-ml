"""Streamlit version of the Airline Operations ML projects.

Run:  streamlit run streamlit_app.py      (from the repository root)
"""
import streamlit as st

st.set_page_config(page_title="Airline Operations ML", layout="wide")

from streamlit_ui.common import STEPS, artifacts_ready  # noqa: E402

if not artifacts_ready():
    st.warning("Models not trained yet. Run `python train_all.py` first (about 2 minutes).")
    if st.button("Train all three now"):
        with st.spinner("Generating data and training models"):
            import train_all
            train_all.main()
        st.rerun()
    st.stop()

from streamlit_ui import call_centre_page, offers_page, overbooking_page  # noqa: E402

PAGES = {
    "Overview": None,
    "Overbooking Optimiser": overbooking_page.render,
    "Offer Recommender": offers_page.render,
    "Call Centre Staffing Forecast": call_centre_page.render,
}
choice = st.sidebar.radio("Project", list(PAGES))
st.sidebar.markdown("---")
st.sidebar.markdown("**Each project covers**\n\n" + "\n".join(f"- {s}" for s in STEPS))
st.sidebar.caption("All data is synthetic, generated with known ground truth. Figures are illustrative.")

if PAGES[choice]:
    PAGES[choice]()
else:
    st.title("Airline Operations ML")
    st.markdown("Three machine learning projects for everyday airline decisions, each taken from data to a working tool.")
    cols = st.columns(3)
    projects = [
        ("Overbooking Optimiser", "How many bookings should each flight accept?",
         "Predicts each passenger's chance of not turning up, then picks the booking limit with the lowest cost of empty seats plus bumped passengers."),
        ("Offer Recommender", "Which offer should the app show this customer?",
         "Scores each eligible offer by chance of buying times margin, and blocks upgrades that would give away seats likely to sell."),
        ("Call Centre Staffing Forecast", "How many agents do we need for the next 48 hours?",
         "Forecasts hourly calls from flight cancellations, then works out the agents needed to answer 80% of calls within 60 seconds."),
    ]
    for c, (name, question, what) in zip(cols, projects):
        with c:
            st.markdown(f"#### {name}\n**{question}**\n\n{what}")
    st.markdown("---")
    st.markdown("### How each project is built")
    blurbs = [
        "Which decision changes, who makes it, and how often.",
        "One business number in pounds or service level, compared with what is done today.",
        "Where the data comes from, and only what is known at decision time.",
        "The simplest model that works, plus the step that turns predictions into an action.",
        "A plain recommendation first, with the detail behind it.",
        "What to watch, and the agreed point to retrain, fall back or switch off.",
    ]
    for s, b in zip(STEPS, blurbs):
        st.markdown(f"**{s}** {b}")
    st.markdown("### Principles")
    st.markdown("""
- **Start from the decision.** The model produces probabilities or forecasts; a simple calculation turns them into an action.
- **Measure in money or service, not just accuracy.** No-shows average out across a cabin, so the overbooking gain is smaller than the accuracy gain.
- **Use only data available at the time.** No check-in status three days out; cancellations counted from when they were announced.
- **Plan for when it stops working.** Each project has agreed triggers to retrain, fall back, or switch off.
""")
