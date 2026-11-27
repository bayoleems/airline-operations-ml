# Airline Operations ML

A side project: three machine learning projects for everyday airline decisions, each built end to end, from data
through to a working tool and the checks that say when to stop trusting it.

![Overbooking Optimiser](docs/screenshots/overbooking-tool.png)

## The three projects

| Project | The decision it supports | How it works | Result against today's method (held-out test data) |
|---|---|---|---|
| **Overbooking Optimiser** | How many bookings to accept on each flight cabin | Predicts each passenger's chance of not turning up, then picks the booking limit with the lowest cost of empty seats plus bumped passengers | **38% fewer bumped passengers** and 1.7% lower total cost |
| **Offer Recommender** | Which single offer (seat, bag, lounge, upgrade) to show each customer in the app | Scores every eligible offer by chance of buying times margin, and blocks upgrades that would give away seats likely to sell | **£7.19 vs £3.79 margin per session**, with the same take rate |
| **Call Centre Staffing Forecast** | How many agents to put on the phones for the next 6 to 48 hours | Forecasts hourly calls from flight cancellations, then works out the agents needed to answer 80% of calls within 60 seconds | **9% vs 30% forecast error** during disruption; service level met in 82% vs 9% of disrupted hours |

## How each project is built

1. **Decision:** what changes, who decides, and how often
2. **Metric and baseline:** one business number in pounds or service level, compared with what is done today
3. **Data:** sources, what one row means, only what is known at decision time, split by time
4. **Model:** the simplest model that works, plus the step that turns predictions into an action
5. **Tool:** a plain recommendation first, with the detail behind it and a way to override it
6. **Monitoring:** what to watch, and the agreed point to retrain, fall back or switch the model off

Two of the datasets contain a planted real-world change (a new travel agent sales channel, and app self-rebooking
reducing calls). The monitoring screens catch both.

## Tech stack

| Layer | Tools |
|---|---|
| Modelling | Python 3.12, pandas, NumPy, scikit-learn (gradient-boosted trees for classification, Poisson and quantile regression), joblib |
| Backend | FastAPI, Pydantic, Uvicorn |
| Frontend | TypeScript, React 18, Vite, Recharts |
| Alternative app | Streamlit, Plotly (all-Python version for quick iteration) |
| Delivery | Docker (multi-stage build), Git |

```mermaid
flowchart LR
  G[Synthetic data<br/>generators] --> T[Training<br/>scikit-learn]
  T --> A[(Saved models<br/>and results)]
  A --> API[FastAPI service]
  API --> UI[React and TypeScript app]
  A --> ST[Streamlit app]
```

## Run it

**With Docker** (nothing else to install), then open http://localhost:8008:

```bash
docker build -t airline-operations-ml . && docker run --rm -p 8008:8008 airline-operations-ml
```

**Without Docker** (needs Python 3.11 or newer and Node 18 or newer), one command:

```bash
./run.sh
```

**For development** with live reload, in two terminals from the repository root:

```bash
.venv/bin/uvicorn api.server:app --port 8008 --reload
```

```bash
cd web && npm install && npm run dev
```

The trained models are included. To regenerate the data and retrain everything (about 2 minutes), run
`python train_all.py`. For the Streamlit version: `pip install -r requirements-streamlit.txt`, then
`streamlit run streamlit_app.py`.

## Screenshots

| | |
|---|---|
| ![Overview](docs/screenshots/overview.png) | ![Offer Recommender](docs/screenshots/offer-recommender-tool.png) |
| **Overview:** each project's headline result and health | **Offer Recommender:** the customer's card and the scores behind it |
| ![Call Centre Staffing what-if](docs/screenshots/call-centre-tool.png) | ![Call Centre Staffing monitoring](docs/screenshots/call-centre-monitoring.png) |
| **Call Centre Staffing:** extra agents needed if flights are cancelled | **Monitoring:** catching a change in customer behaviour |

## Project structure

| Folder or file | What it holds |
|---|---|
| `overbooking/` | Booking data generator, no-show model, overbooking cost optimiser |
| `offers/` | App session data generator, offer model, offline policy evaluation |
| `call_centre/` | Hourly call data generator, forecast models, Erlang C staffing, what-if scenarios |
| `common/` | Shared monitoring checks: drift, calibration, forecast error |
| `artifacts/` | Trained models and results, one folder per project |
| `api/` | FastAPI service; also serves the built web app |
| `web/` | React and TypeScript web app |
| `streamlit_app.py`, `streamlit_ui/` | Streamlit version of the app |
| `train_all.py` | Regenerates the data and retrains all three projects |
| `docs/` | Project details and screenshots |

More detail on each project is in [docs/PROJECTS.md](docs/PROJECTS.md). Every technical term is explained in the
app's Glossary page.

## With real data, next steps would be

- Replace the generators with reservations, departure control, app and telephony extracts; the pipelines and app stay the same.
- Shadow-run each model next to the current process, then A/B test by flight, customer or day.
- Schedule retraining and connect the monitoring checks to alerts.

## Notes

This is an independent project and is not affiliated with or endorsed by any airline. All data is synthetic, generated
with known rules so the models can be checked against the truth, and every figure, including costs and prices, is
illustrative.

## Author

Built by **Saleem Adebayo**. Connect with me on [LinkedIn](https://www.linkedin.com/in/saleem-adebayo/).
