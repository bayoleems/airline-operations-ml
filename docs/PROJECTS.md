# Project details

Each project follows the same six steps: decision, metric and baseline, data, model, tool, and monitoring.
All data is synthetic and every figure is illustrative.

## Overbooking Optimiser

1. **Decision:** the authorisation level, meaning how many bookings each cabin of each flight may accept above its
   seats. Revenue Management resets it daily until departure.
2. **Metric and baseline:** total cost of empty seats plus bumped passengers per departure, with bumped passengers per
   10,000 as a guardrail. Today's method applies the historical no-show rate for the route and cabin to everyone.
3. **Data:** one row per booked passenger with fare type, sales channel, booking lead time, party size, connection,
   loyalty tier and past no-shows, and whether they boarded. Split by time. Check-in status is excluded because it does
   not exist three days before departure.
4. **Model:** gradient-boosted trees give each passenger a no-show probability. Combining them gives the odds of each
   possible number of passengers turning up, and the optimiser picks the limit with the lowest expected cost.
5. **Tool:** a Revenue Management analyst sees the recommended limit, today's rule, the chance anyone is bumped,
   the cost curve and the riskiest bookings, and can override with a logged reason.
6. **Monitoring:** predicted against actual no-shows each week, drift in sales channel and fare mix, and cost against a
   holdout of flights still on the old rule. A new travel agent partner is planted from September and is caught.

**Result:** 38% fewer bumped passengers and 1.7% lower total cost. The model ranks passengers far better
(AUC 0.73 vs 0.57), but no-shows average out across a cabin, so the money gain is smaller than the accuracy gain.

## Offer Recommender

1. **Decision:** which single offer card to show when a customer opens their booking in the app, or none.
2. **Metric and baseline:** margin per app session after displacement cost; take rate and complaints as guardrails.
   Today's method is a fixed list of rules.
3. **Data:** one row per offer shown, with trip and customer context, the price, whether it was bought, and the
   probability the old system had of showing it. A random 20% of sessions show a random eligible offer, so new
   policies can be evaluated fairly on past data.
4. **Model:** one gradient-boosted classifier for the chance of buying each offer, multiplied by its margin.
   Upgrades are blocked when the premium cabin is likely to sell out anyway.
5. **Tool:** the customer sees one card with a plain reason; the commercial team sees the scores behind it.
6. **Monitoring:** take rate against prediction per offer, a permanent 5% holdout on the old rules, and a retrain
   whenever prices or the offer catalogue change.

**Result:** £7.19 vs £3.79 margin per session at the same take rate, estimated offline. It needs an A/B test to
confirm, because a sale in the app is not always an extra sale.

## Call Centre Staffing Forecast

1. **Decision:** how many agents to have on the phones each hour for the next 6 to 48 hours: overtime, partner surge
   capacity, cancelled training, or a phone message pointing customers to app self-rebooking.
2. **Metric and baseline:** forecast error during disruption, and the share of hours meeting the service level of 80%
   of calls answered within 60 seconds, per pound of agent cost. Today's method uses the same hour last week.
3. **Data:** hourly calls joined to scheduled passengers and to passengers on cancelled flights, timed by when the
   cancellation was announced. Features include cancellations in the last 6, 24 and 48 hours.
4. **Model:** gradient-boosted regressors for expected calls and for cautious (90th percentile) forecasts. Erlang C
   turns calls and handle time into agents.
5. **Tool:** the duty manager enters planned cancellations and sees calls and extra agents per hour, or replays a past
   disruption.
6. **Monitoring:** bias during disruption per event, and retraining after process changes. App self-rebooking is
   planted from mid-September; the model then over-forecasts and the checks flag it.

**Result:** 9% vs 30% forecast error during disruption. Staffing to the cautious forecast meets service level in 82%
of disrupted hours, against 9% today, for 10% more agent cost.

## API

| Endpoint | What it returns |
|---|---|
| `GET /api/overbooking/summary`, `GET /api/overbooking/flights` | Results, monitoring, and the list of flight cabins |
| `GET /api/overbooking/flight?flight_id=&cabin=&db=&spoil=` | Recommended limit, cost curve and show-up odds for one flight cabin |
| `GET /api/offers/summary`, `POST /api/offers/score` | Policy comparison; live scores for a customer you describe |
| `GET /api/call-centre/summary`, `GET /api/call-centre/event/{id}` | Accuracy and staffing results; replay of a past disruption |
| `POST /api/call-centre/whatif` | Calls and extra agents for planned cancellations |
