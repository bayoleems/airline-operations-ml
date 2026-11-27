# Airline Operations ML Case Studies

A side project: three machine-learning problems an airline deals with every day, each built end to end, from data
through to a tool someone could use and the checks that say when to stop trusting it.

![No-show model setting an overbooking limit](docs/screenshots/noshow-tool.png)

| Case | The decision | What I built | Result vs today's method* |
|---|---|---|---|
| **No-shows → overbooking** | How many bookings to accept on each flight cabin | Passenger-level no-show model + cost optimiser (empty seats vs bumped passengers) | **38% fewer bumped passengers**, 1.7% lower total cost |
| **In-app offers** | Which single offer (seat, bag, lounge, upgrade…) to show a customer | Purchase-likelihood model × margin, with upgrade displacement cost and guardrails | **£7.19 vs £3.79 margin per session**, same take rate |
| **Call centre in disruption** | How many agents to put on the phones for the next 6–48 hours | Hourly call forecast driven by cancellations + Erlang C staffing | **9% vs 30% forecast error** in disruption; service level met in 82% vs 9% of disrupted hours |

\*On held-out test periods of synthetic data. See [Notes](#notes).

## How each case is built

Every case follows the same six steps, which is also how I'd answer "how would you build X?":

1. **Decision:** what changes, who decides, how often
2. **Metric & baseline:** one business number (£ or service level) and what's done today
3. **Data:** sources, one row = what, only what's known at decision time, time-based split
4. **Model:** the simplest model that works, plus the step that turns predictions into an action
5. **Tool:** what the user sees, a plain recommendation first, and how they override it
6. **Monitoring & retirement:** what to watch and the pre-agreed point to retrain, fall back or switch off

Two of the datasets contain a planted real-world change (a new travel-agent channel; app self-rebooking reducing calls),
and the monitoring screens catch both.

## Tech stack

| Layer | Tools |
|---|---|
| Modelling | Python 3.12, pandas, NumPy, scikit-learn (gradient-boosted trees: classifier, Poisson and quantile regression), joblib |
| Backend | FastAPI, Pydantic, Uvicorn |
| Frontend | TypeScript, React 18, Vite, Recharts |
| Alternative UI | Streamlit, Plotly (all-Python version for quick iteration) |
| Delivery | Docker (multi-stage build), Git |

```mermaid
flowchart LR
  G[Synthetic data<br/>generators] --> T[Training pipelines<br/>scikit-learn]
  T --> A[(Saved models<br/>and results)]
  A --> API[FastAPI<br/>JSON API]
  API --> UI[React + TypeScript UI]
  A --> ST[Streamlit app]
```

## Run it

**Docker** (nothing else to install), then open http://localhost:8008:

```bash
docker build -t airline-ml-cases . && docker run --rm -p 8008:8008 airline-ml-cases
```

**Without Docker** (needs Python 3.11+ and Node 18+), one command:

```bash
./run.sh
```

**For development** (hot reload), in two terminals from `ba-ml-cases/`:

```bash
.venv/bin/uvicorn api.server:app --port 8008 --reload
```

```bash
cd web && npm install && npm run dev
```

The trained models are included. To regenerate the data and retrain everything (about 2 minutes):
`cd ba-ml-cases && .venv/bin/python run_all.py`. The Streamlit version runs with
`pip install -r requirements-streamlit.txt && streamlit run app.py`.

## Screenshots

| | |
|---|---|
| ![Overview](docs/screenshots/overview.png) | ![Offer recommender](docs/screenshots/offers-tool.png) |
| **Overview:** each case's headline result and health | **Offers:** the customer's card and the scores behind it |
| ![Call-centre what-if](docs/screenshots/callcentre-tool.png) | ![Call-centre monitoring](docs/screenshots/callcentre-monitoring.png) |
| **Call centre:** extra agents needed if flights are cancelled | **Monitoring:** catching a change in customer behaviour |

## Project structure

```
ba-ml-cases/
├── p1_noshow/        data generator, model, overbooking optimiser
├── p2_offers/        data generator, model, offline policy evaluation
├── p3_callcentre/    data generator, forecast models, Erlang C, what-if
├── common/           monitoring helpers (drift, calibration, forecast error)
├── artifacts/        trained models and results
├── api/              FastAPI service (also serves the built UI)
├── web/              React + TypeScript UI
├── ui/, app.py       Streamlit UI
└── run_all.py        regenerate data and retrain everything
```

More detail on each case, including the two-minute spoken answers, is in
[ba-ml-cases/README.md](ba-ml-cases/README.md). Every term used is explained in the app's Glossary page.

## With real data, next steps would be

- Replace the generators with reservations, departure-control, app and telephony extracts; the pipelines and UI stay the same.
- Shadow-run each model next to the current process, then A/B test (by flight, customer or day).
- Schedule retraining and connect the monitoring checks to alerts.

## Notes

This is an independent project and is not affiliated with or endorsed by any airline. All data is synthetic, generated
with known rules so the models can be checked against the truth, and every figure (including costs and prices) is
illustrative.
