"""Forecast hourly call volume during disruption and turn it into staffing.

Pipeline
  1. Time split: train to Feb 2026, test Mar-mid Sep 2026, live mid Sep-Nov 2026
     (after the self-service rebooking launch, a planted structural break).
  2. Baseline: seasonal naive, same hour last week (lag_168).
  3. Model: gradient-boosted regressors: Poisson loss for the point forecast,
     quantile loss for P10 / P90.
  4. Decision: Erlang C turns calls/hour + handle time into agents needed to
     answer 80% of calls within 60 seconds. Compare staffing from each forecast
     against what actually arrived.
"""
from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from common.monitoring import psi_table, wape
from call_centre import data as d

ART = Path(__file__).resolve().parents[1] / "artifacts" / "call_centre"
TRAIN_END = pd.Timestamp("2026-03-01")
TEST_END = pd.Timestamp("2026-09-15")
SL_TARGET, SL_SECONDS = 0.80, 60
SHRINKAGE = 0.30  # breaks, training, sickness: rostered agents needed = on-phone agents / (1 - shrinkage)
COST_PER_AGENT_HOUR = 28.0
DISRUPTED = "cancel_pax_0_48"
DISRUPTED_MIN = 5000  # an hour counts as "disrupted" if >5k pax were cancelled in the previous 48h


# ---------------------------------------------------------------- Erlang C
def _erlang_sl(n_max: int, A: np.ndarray, aht_s: np.ndarray, t: float):
    """Yield (N, service_level array) for N = 1..n_max, vectorised over hours."""
    B = np.ones_like(A)
    for N in range(1, n_max + 1):
        B = A * B / (N + A * B)
        with np.errstate(divide="ignore", invalid="ignore"):
            C = N * B / (N - A * (1 - B))
            sl = np.where(N > A, 1 - C * np.exp(-(N - A) * t / aht_s), 0.0)
        yield N, np.clip(sl, 0, 1)


def agents_required(calls: np.ndarray, aht_min: np.ndarray, target=SL_TARGET, t=SL_SECONDS) -> np.ndarray:
    calls = np.maximum(np.asarray(calls, float), 0.01)
    aht_s = np.asarray(aht_min, float) * 60
    A = calls * aht_s / 3600
    need = np.full(len(A), -1)
    n_max = int(A.max() * 1.3 + 30)
    for N, sl in _erlang_sl(n_max, A, aht_s, t):
        hit = (need < 0) & (sl >= target)
        need[hit] = N
        if (need >= 0).all():
            break
    need[need < 0] = n_max
    return need


def service_level(agents: np.ndarray, calls: np.ndarray, aht_min: np.ndarray, t=SL_SECONDS) -> np.ndarray:
    calls = np.maximum(np.asarray(calls, float), 0.01)
    aht_s = np.asarray(aht_min, float) * 60
    A = calls * aht_s / 3600
    agents = np.asarray(agents)
    out = np.zeros(len(A))
    for N, sl in _erlang_sl(int(agents.max()), A, aht_s, t):
        out[agents == N] = sl[agents == N]
    return out


# ---------------------------------------------------------------- training
def fit_models(train: pd.DataFrame) -> dict:
    common = dict(max_iter=500, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=40, random_state=0)
    models = {"mean": HistGradientBoostingRegressor(loss="poisson", **common)}
    for q in (0.1, 0.9):
        models[f"q{int(q * 100)}"] = HistGradientBoostingRegressor(loss="quantile", quantile=q, **common)
    for m in models.values():
        m.fit(train[d.FEATURES], train.calls)
    return models


def predict(models: dict, x: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=x.index)
    out["model"] = models["mean"].predict(x[d.FEATURES])
    out["p10"] = np.minimum(models["q10"].predict(x[d.FEATURES]), out.model)
    out["p90"] = np.maximum(models["q90"].predict(x[d.FEATURES]), out.model)
    return out


def staffing_eval(x: pd.DataFrame) -> pd.DataFrame:
    """Staff each hour from a forecast, then see what service level the real calls got.
    Handle time is taken from the previous hour (known at decision time)."""
    aht_known = x.aht_min.shift(1).bfill().values
    rows = []
    for name, col in [("Baseline (last week)", "baseline"), ("Model P50", "model"), ("Model P90", "p90"),
                      ("Perfect foresight", "calls")]:
        aht = x.aht_min.values if col == "calls" else aht_known
        agents = agents_required(x[col].values, aht)
        sl = service_level(agents, x.calls.values, x.aht_min.values)
        late = x.calls.values * (1 - sl)
        dis = x[DISRUPTED].values > DISRUPTED_MIN
        rows.append({
            "policy": name,
            "agent_hours": int(agents.sum() / (1 - SHRINKAGE)),
            "cost_gbp": agents.sum() / (1 - SHRINKAGE) * COST_PER_AGENT_HOUR,
            "hours_meeting_SL_%": 100 * (sl >= SL_TARGET).mean(),
            "disrupted_hours_meeting_SL_%": 100 * (sl[dis] >= SL_TARGET).mean(),
            "calls_waiting_over_60s": int(late.sum()),
            "calls_waiting_over_60s_disrupted": int(late[dis].sum()),
        })
    return pd.DataFrame(rows)


def run(verbose: bool = True) -> dict:
    ART.mkdir(parents=True, exist_ok=True)
    df, events = d.generate()
    df[DISRUPTED] = df.cancel_pax_0_6 + df.cancel_pax_6_24 + df.cancel_pax_24_48
    df["baseline"] = df.lag_168
    train = df[df.ts < TRAIN_END]
    test = df[(df.ts >= TRAIN_END) & (df.ts < TEST_END)].copy()
    live = df[df.ts >= TEST_END].copy()

    models = fit_models(train)
    for x in (test, live):
        x[["model", "p10", "p90"]] = predict(models, x)

    def acc(x):
        dis = x[DISRUPTED] > DISRUPTED_MIN
        return {
            "wape_baseline": wape(x.calls, x.baseline), "wape_model": wape(x.calls, x.model),
            "wape_baseline_disrupted": wape(x.calls[dis], x.baseline[dis]),
            "wape_model_disrupted": wape(x.calls[dis], x.model[dis]),
            "p10_p90_coverage": float(((x.calls >= x.p10) & (x.calls <= x.p90)).mean()),
            "disrupted_share_of_hours": float(dis.mean()),
        }

    staffing = staffing_eval(test)

    # monitoring: monthly accuracy and bias on disrupted hours, incl. live period after the break
    allp = pd.concat([test.assign(period="test"), live.assign(period="live")])
    allp["ym"] = allp.ts.dt.to_period("M").astype(str)
    dis = allp[allp[DISRUPTED] > DISRUPTED_MIN]
    monthly = allp.groupby("ym").apply(lambda g: pd.Series({
        "wape_model": wape(g.calls, g.model), "wape_baseline": wape(g.calls, g.baseline)}), include_groups=False).reset_index()
    monthly_bias = dis.groupby("ym").apply(lambda g: pd.Series({
        "bias_pct_disrupted": 100 * (g.model.sum() - g.calls.sum()) / g.calls.sum(),
        "disrupted_hours": len(g)}), include_groups=False).reset_index()
    monthly = monthly.merge(monthly_bias, on="ym", how="left")

    ev = events.copy()
    ev = ev[(ev.start >= TRAIN_END) & (ev.type != "local_delay")].sort_values("cancelled_pax", ascending=False)

    result = {
        "acc_test": acc(test), "acc_live": acc(live),
        "staffing": staffing,
        "monthly": monthly,
        "drift": psi_table(train, live, ["cancel_pax_0_6", "scheduled_pax", "lag_168", "hour"]),
        "events": ev.reset_index(drop=True),
        "n": {"train": len(train), "test": len(test), "live": len(live), "events": len(events)},
        "sample_rows": df.head(200),
            }
    joblib.dump(models, ART / "models.joblib")
    joblib.dump(result, ART / "results.joblib")
    joblib.dump(pd.concat([test, live]), ART / "series.joblib")
    if verbose:
        print("P3 test", {k: round(v, 3) for k, v in result["acc_test"].items()})
        print("P3 live", {k: round(v, 3) for k, v in result["acc_live"].items()})
        print(staffing.round(1).to_string())
    return result


if __name__ == "__main__":
    run()
