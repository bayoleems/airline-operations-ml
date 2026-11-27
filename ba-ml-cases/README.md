# Airline ML case studies: end-to-end practice projects

Three "How would you build X for British Airways?" cases. Each one is built end to end with synthetic data,
a trained model, a decision layer, two UIs (Streamlit and React + TypeScript) and a monitoring story.
Every case follows the same six steps, so the structure becomes automatic:

**Decision → Metric & baseline → Data → Model → Tool (UI) → Monitoring & retirement**

## Run it

```bash
cd ba-ml-cases
python -m venv .venv && source .venv/bin/activate   # or: uv venv .venv
pip install -r requirements.txt
python run_all.py          # optional: regenerate data and retrain (~2 min); trained models are already included
```

### Option A: Streamlit UI

```bash
pip install -r requirements-streamlit.txt
streamlit run app.py
```

### Option B: TypeScript UI (React + Vite) over a FastAPI service

Development, two terminals (hot reload; Vite proxies `/api` to port 8008):

```bash
uvicorn api.server:app --port 8008 --reload
cd web && npm install && npm run dev        # http://localhost:5173
```

Single process, no Node server needed after the build:

```bash
cd web && npm install && npm run build && cd ..
uvicorn api.server:app --port 8008          # UI and API at http://localhost:8008
```

| Endpoint | What it does |
|---|---|
| `GET /api/p1/summary` · `GET /api/p1/flights` | Metrics, monitoring and the list of flight-cabins |
| `GET /api/p1/flight?flight_id=&cabin=&db=&spoil=` | Overbooking recommendation, cost curve, show-up distribution |
| `GET /api/p2/summary` · `POST /api/p2/score` | Policy evaluation; score every offer for a customer you describe |
| `GET /api/p3/summary` · `GET /api/p3/event/{id}` | Forecast accuracy, staffing; replay a past disruption |
| `POST /api/p3/whatif` | Calls and extra agents for planned cancellations |

The TypeScript UI opens each case with an "at a glance" card (the decision, the result vs today, and model health now),
leads each tool with a plain recommendation, and explains jargon on hover. All definitions are also on the Glossary page
(`web/src/glossary.ts`).

Both UIs use the same model code: shared helpers live in the case folders
(`p1_noshow/model.py`, `p2_offers/data.py`, `p3_callcentre/whatif.py`).

## What's inside

| Folder | Decision | Model | Decision layer | Headline result (test period) |
|---|---|---|---|---|
| `p1_noshow/` | Overbooking authorisation level per flight-cabin | GBM P(no-show) per passenger | Poisson-binomial show-up distribution → minimise denied-boarding + empty-seat cost | AUC 0.73 vs 0.57; 38% fewer denied boardings and lower total cost than the route-average baseline |
| `p2_offers/` | Which one offer card to show in the app | GBM P(accept \| customer, offer, price) | argmax P × margin, net of upgrade displacement; eligibility guardrails | Margin per session ~£7.2 vs £3.8 for the current rule (IPS estimate ≈ ground truth) |
| `p3_callcentre/` | Agents per hour over the next 6–48h | GBM Poisson + P10/P90 quantiles on calls/hour | Erlang C → agents for 80% answered in 60s | WAPE on disrupted hours 9% vs 30%; SL met in 82% of disrupted hours (P90 staffing) vs 9% |

Each synthetic dataset has a **planted drift** so the monitoring tab has something to catch:
- P1: a new OTA partner from Sep 2026 doubles the OTA share and no-show rate, so the model under-predicts
- P3: app self-service rebooking launches 15 Sep 2026, so fewer calls per disrupted passenger and the model over-forecasts

`common/monitoring.py` holds the shared PSI, calibration and WAPE helpers.

## The two-minute spoken answers

### 1. No-shows → overbooking
1. **Decision:** the authorisation level (seats sold above capacity) per flight × cabin, re-set daily by RM.
2. **Metric:** £ spoilage + denied-boarding cost per departure; guardrail is involuntary DBs per 10k pax.
   Baseline: historical no-show rate by route × cabin.
3. **Data:** PNR (fare family, channel, lead time, party, connection), loyalty history, schedule; label from DCS.
   Time split; no check-in status (it doesn't exist at T-3d).
4. **Model:** calibrated GBM → per-passenger probabilities → Poisson-binomial distribution of shows → pick
   the k that minimises expected cost. Calibration matters more than AUC because the optimiser sums probabilities.
5. **UI:** RM analyst sees the recommended level, P(any denied boarding), the cost curve and the riskiest
   bookings, and can override with a logged reason.
6. **Monitor:** weekly predicted vs actual no-shows per flight, PSI on channel and fare mix, A/B cost against
   holdout flights. Retrain if calibration error > 0.01; retire to the rule if it doesn't beat the holdout for 8 weeks.

### 2. Upgrade & ancillary offers
1. **Decision:** which single card to show in Manage My Booking (or none).
2. **Metric:** incremental ancillary margin per session net of displacement; guardrails are take rate,
   complaints and premium yield. Baseline: the current waterfall rule.
3. **Data:** logged impressions with **propensity** (exploration slice), PNR, loyalty, app events, and inventory load factor.
4. **Model:** GBM P(accept | x, offer, price) × margin, with eligibility rules and a displacement cut-off.
   Offline IPS evaluation before an A/B test; a contextual bandit as v2.
5. **UI:** customer sees one card with a plain reason; the commercial team sees the scores and guardrails.
6. **Monitor:** take-rate calibration per offer, permanent 5% holdout, exploration health. Retrain on any
   catalogue or price change; retire if the holdout catches up. Trap to name: acceptance ≠ incrementality.

### 3. Call-centre demand in disruption
1. **Decision:** agents per hour for the next 6–48h (overtime, partner surge, cancelling training, IVR deflection).
2. **Metric:** WAPE on disrupted hours, P10–P90 coverage, % of disrupted hours meeting SL per £.
   Baseline: same hour last week.
3. **Data:** ACD calls *offered* (not handled), OCC cancellations by **announcement time**, schedule, calendar,
   handle time. Key feature: passengers cancelled in the 0–6 / 6–24 / 24–48h windows.
4. **Model:** GBM with Poisson loss plus quantile models; Erlang C converts the forecast to agents. Staff to a
   quantile (a business choice between cost and service).
5. **UI:** WFM duty manager gets an event view (forecast band + agent gap) and a what-if for planned cancellations.
6. **Monitor:** bias on disrupted hours per event, coverage, service level. Retrain after process changes
   (IVR, self-service), and fall back to the baseline if the model is worse on disrupted hours.

## Caveats
All data is synthetic and every £ figure is illustrative. In the no-show simulation, the overbooking decision
sees the full booking list for each flight, which simplifies the real day-by-day re-optimisation.
