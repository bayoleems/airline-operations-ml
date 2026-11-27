"""Train the passenger no-show model and turn it into an overbooking decision.

Pipeline
  1. Time-based split: train Jan 2025-Apr 2026, test May-Aug 2026, "live" Sep-Oct 2026.
  2. Baseline: historical no-show rate per (route, cabin), which is what a
     traditional RM system uses.
  3. Model: gradient-boosted classifier on passenger-level features.
  4. Decision: for each flight compartment pick the authorisation level
     (capacity + k) that minimises expected cost = denied-boarding cost +
     empty-seat (spoilage) cost, using the Poisson-binomial distribution of
     shows implied by per-passenger probabilities.
  5. Score both policies on what actually happened in the test period.
"""
from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

from common.monitoring import calibration_table, expected_calibration_error, psi_table
from overbooking import data as d

ART = Path(__file__).resolve().parents[1] / "artifacts" / "overbooking"
TRAIN_END = pd.Timestamp("2026-05-01")
TEST_END = pd.Timestamp("2026-09-01")
MAX_OVERBOOK_PCT = 0.25


def show_distribution_prefixes(p_show: np.ndarray, cap: int):
    """Yield (k, dist) for k = 0.. where dist is the PMF of shows among the first cap+k bookings."""
    n = len(p_show)
    dist = np.zeros(n + 1)
    dist[0] = 1.0
    for i, ps in enumerate(p_show, start=1):
        new = dist * (1 - ps)
        new[1:] += dist[:-1] * ps
        dist = new
        if i >= cap:
            yield i - cap, dist[: i + 1]


def expected_costs(p_show: np.ndarray, cap: int, db_cost: float, spoil_cost: float, kmax: int) -> pd.DataFrame:
    rows = []
    s = np.arange(len(p_show) + 1)
    for k, dist in show_distribution_prefixes(p_show[: cap + kmax], cap):
        ss = s[: len(dist)]
        e_db = float((np.maximum(ss - cap, 0) * dist).sum())
        e_sp = float((np.maximum(cap - ss, 0) * dist).sum())
        rows.append({"k": k, "exp_denied": e_db, "exp_empty": e_sp, "exp_cost": e_db * db_cost + e_sp * spoil_cost})
    return pd.DataFrame(rows)


def p_any_denied(p_noshow, cap: int, k: int) -> float:
    """Probability that at least one passenger is denied boarding at authorisation cap+k."""
    for kk, dist in show_distribution_prefixes(1 - p_noshow[: cap + k], cap):
        if kk == k:
            return float(dist[cap + 1:].sum())
    return 0.0


def realised(noshow: np.ndarray, cap: int, k: int, db_cost: float, spoil_cost: float):
    shows = int((1 - noshow[: cap + k]).sum())
    denied = max(shows - cap, 0)
    empty = max(cap - shows, 0)
    return denied, empty, denied * db_cost + empty * spoil_cost


def choose_k(p_noshow: np.ndarray, cap: int, db_cost: float, spoil_cost: float) -> tuple[int, pd.DataFrame]:
    kmax = min(len(p_noshow) - cap, int(cap * MAX_OVERBOOK_PCT))
    if kmax <= 0:
        return 0, pd.DataFrame()
    curve = expected_costs(1 - p_noshow, cap, db_cost, spoil_cost, kmax)
    return int(curve.loc[curve.exp_cost.idxmin(), "k"]), curve


def simulate_policies(df: pd.DataFrame) -> pd.DataFrame:
    """Run the overbooking decision for every compartment in df under each policy."""
    out = []
    for (fid, cabin), g in df.groupby(["flight_id", "cabin"], observed=True, sort=False):
        g = g.sort_values("booking_seq")
        cap = int(g.capacity.iloc[0])
        key = (g.haul.iloc[0], cabin)
        db, sp = d.DB_COST[key], d.SPOIL_COST[key]
        y = g.noshow.values
        rec = {"flight_id": fid, "cabin": cabin, "haul": key[0], "dep_date": g.dep_date.iloc[0],
               "capacity": cap, "demand": len(g)}
        for name, p in [("baseline", g.p_baseline.values), ("model", g.p_model.values)]:
            k, _ = choose_k(p, cap, db, sp)
            den, emp, cost = realised(y, cap, k, db, sp)
            rec.update({f"{name}_k": k, f"{name}_denied": den, f"{name}_empty": emp, f"{name}_cost": cost})
        den, emp, cost = realised(y, cap, 0, db, sp)
        rec.update({"none_k": 0, "none_denied": den, "none_empty": emp, "none_cost": cost})
        out.append(rec)
    return pd.DataFrame(out)


def run(verbose: bool = True) -> dict:
    ART.mkdir(parents=True, exist_ok=True)
    df = d.generate()
    train = df[df.dep_date < TRAIN_END].copy()
    test = df[(df.dep_date >= TRAIN_END) & (df.dep_date < TEST_END)].copy()
    live = df[df.dep_date >= TEST_END].copy()

    # ---- baseline: historical rate by route x cabin
    base_rates = train.groupby(["dest", "cabin"], observed=True).noshow.mean().rename("p_baseline").reset_index()
    overall = train.noshow.mean()

    def add_baseline(x):
        x = x.merge(base_rates, on=["dest", "cabin"], how="left")
        x["p_baseline"] = x["p_baseline"].fillna(overall)
        return x

    train, test, live = add_baseline(train), add_baseline(test), add_baseline(live)

    # ---- model
    clf = HistGradientBoostingClassifier(
        max_iter=300, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=200,
        l2_regularization=1.0, categorical_features="from_dtype", early_stopping=True,
        validation_fraction=0.15, random_state=0,
    )
    clf.fit(train[d.FEATURES], train.noshow)
    for x in (train, test, live):
        x["p_model"] = clf.predict_proba(x[d.FEATURES])[:, 1]

    metrics = {}
    for name in ("baseline", "model"):
        p = test[f"p_{name}"]
        metrics[name] = {
            "auc": roc_auc_score(test.noshow, p),
            "log_loss": log_loss(test.noshow, p),
            "brier": brier_score_loss(test.noshow, p),
            "ece": expected_calibration_error(test.noshow.values, p.values),
        }

    # flight-level accuracy: predicted vs actual no-shows per compartment
    comp = test.groupby(["flight_id", "cabin"], observed=True).agg(
        actual=("noshow", "sum"), baseline=("p_baseline", "sum"), model=("p_model", "sum"))
    for name in ("baseline", "model"):
        metrics[name]["compartment_mae_noshows"] = float((comp[name] - comp.actual).abs().mean())

    # ---- decision simulation
    sim = simulate_policies(test)
    sim_live = simulate_policies(live)

    # ---- feature importance (permutation on a sample, cheap)
    from sklearn.inspection import permutation_importance
    samp = test.sample(30000, random_state=0)
    pi = permutation_importance(clf, samp[d.FEATURES], samp.noshow, scoring="neg_log_loss", n_repeats=3, random_state=0)
    importance = pd.DataFrame({"feature": d.FEATURES, "importance": pi.importances_mean}).sort_values("importance", ascending=False)

    # ---- monitoring: monthly calibration and drift, incl. the live period
    allp = pd.concat([test.assign(period="test"), live.assign(period="live")])
    allp["ym"] = allp.dep_date.dt.to_period("M").astype(str)
    monthly = allp.groupby("ym").agg(actual=("noshow", "mean"), predicted=("p_model", "mean"),
                                    baseline=("p_baseline", "mean"), ota_share=("channel", lambda s: (s == "ota").mean())).reset_index()
    drift = psi_table(train, live, ["channel", "fare_family", "tier", "lead_days", "haul", "connecting", "prior_trips"])
    live_metrics = {"auc": roc_auc_score(live.noshow, live.p_model),
                    "ece": expected_calibration_error(live.noshow.values, live.p_model.values)}

    result = {
        "metrics": metrics,
        "live_metrics": live_metrics,
        "calibration": {n: calibration_table(test.noshow.values, test[f"p_{n}"].values) for n in ("baseline", "model")},
        "sim": sim,
        "sim_live": sim_live,
        "importance": importance,
        "monthly": monthly,
        "drift": drift,
        "train_rate": float(train.noshow.mean()),
        "n": {"train": len(train), "test": len(test), "live": len(live),
              "flights": int(df.flight_id.nunique())},
        "sample_rows": df.head(200),
    }
    joblib.dump(clf, ART / "model.joblib")
    joblib.dump(base_rates, ART / "base_rates.joblib")
    joblib.dump(result, ART / "results.joblib")
    # keep test bookings for the interactive flight explorer
    joblib.dump(test, ART / "test_bookings.joblib")

    if verbose:
        print("P1 no-show", {k: {m: round(v, 4) for m, v in vv.items()} for k, vv in metrics.items()})
        tot = sim[["none_cost", "baseline_cost", "model_cost"]].sum()
        print("P1 realised cost (test):", tot.round(0).to_dict())
    return result


if __name__ == "__main__":
    run()
