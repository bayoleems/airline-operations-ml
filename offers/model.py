"""Train the offer-acceptance model and evaluate the resulting offer policy offline.

Pipeline
  1. Time split: first 9 months train, last 3 months test.
  2. Model: one gradient-boosted classifier P(accept | customer, offer, price).
  3. Policy: show the eligible offer with the highest expected margin
     P(accept) x margin, where upgrade margin already nets off displacement.
  4. Offline evaluation with IPS / self-normalised IPS on the logged test
     sessions, against the current business rule and a random policy. Because
     the data is synthetic we also have the true expected value, which shows
     how trustworthy the IPS estimate is.
"""
from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

from common.monitoring import calibration_table, expected_calibration_error, psi_table
from offers import data as d

ART = Path(__file__).resolve().parents[1] / "artifacts" / "offers"
SPLIT = pd.Timestamp("2026-08-01")


def score_all_offers(clf, c: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return P(accept), margin and eligibility matrices (n x offers)."""
    n = len(c)
    P = np.zeros((n, len(d.OFFERS)))
    M = np.zeros((n, len(d.OFFERS)))
    haul = c.haul.astype(str).values
    lf = c.premium_load_factor.values
    for j, o in enumerate(d.OFFERS):
        x = c[d.CUSTOMER_FEATURES].copy()
        x["offer"] = o
        x["price"] = [d.price(o, h) for h in haul]
        x = d.set_categories(x)
        P[:, j] = clf.predict_proba(x[d.MODEL_FEATURES])[:, 1]
        M[:, j] = [d.margin(o, h, l) for h, l in zip(haul, lf)]
    E = d.eligibility_matrix(c)
    return P, M, E


def model_policy(P, M, E, min_margin: float = 0.0) -> np.ndarray:
    ev = np.where(E & (M > min_margin), P * M, -np.inf)
    # fall back to any eligible offer if all margins are negative
    fallback = np.where(E, P * M, -np.inf)
    choice = np.where(np.isfinite(ev).any(1), ev.argmax(1), fallback.argmax(1))
    return np.array(d.OFFERS)[choice]


def ips(test: pd.DataFrame, policy_offers: np.ndarray) -> dict:
    match = (test.offer.astype(str).values == policy_offers).astype(float)
    w = match / test.propensity.values
    r = test.reward.values
    return {"ips": float((w * r).mean()), "snips": float((w * r).sum() / w.sum()), "matches": int(match.sum())}


def true_value(test: pd.DataFrame, policy_offers: np.ndarray) -> dict:
    """Ground-truth expected margin & accept rate per session (only possible with a simulator)."""
    p = np.zeros(len(test))
    m = np.zeros(len(test))
    for o in d.OFFERS:
        mask = policy_offers == o
        if mask.any():
            sub = test[mask]
            p[mask] = d.true_accept_prob(sub, o)
            m[mask] = [d.margin(o, h, l) for h, l in zip(sub.haul.astype(str), sub.premium_load_factor)]
    return {"true_margin_per_session": float((p * m).mean()), "true_accept_rate": float(p.mean())}


def run(verbose: bool = True) -> dict:
    ART.mkdir(parents=True, exist_ok=True)
    df = d.generate()
    train, test = df[df.session_date < SPLIT].copy(), df[df.session_date >= SPLIT].copy().reset_index(drop=True)

    clf = HistGradientBoostingClassifier(
        max_iter=400, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=100,
        categorical_features="from_dtype", early_stopping=True, random_state=0,
    )
    clf.fit(train[d.MODEL_FEATURES], train.accepted)
    test["p_model"] = clf.predict_proba(test[d.MODEL_FEATURES])[:, 1]

    per_offer = []
    for o in d.OFFERS:
        t = test[test.offer == o]
        per_offer.append({"offer": o, "label": d.LABELS[o], "impressions": len(t), "accept_rate": t.accepted.mean(),
                          "predicted": t.p_model.mean(),
                          "auc": roc_auc_score(t.accepted, t.p_model) if t.accepted.nunique() > 1 else np.nan,
                          "avg_margin_if_sold": t.margin.mean()})
    per_offer = pd.DataFrame(per_offer)

    P, M, E = score_all_offers(clf, test)
    rng = np.random.default_rng(0)
    policies = {
        "Current rule": np.array([d.business_rule(r) for r in test[d.CUSTOMER_FEATURES].astype(object).to_dict("records")]),
        "Random eligible": np.array([rng.choice(np.array(d.OFFERS)[e]) for e in E]),
        "Highest-margin offer": np.array(d.OFFERS)[np.where(E, M, -np.inf).argmax(1)],
        "ML: max expected margin": model_policy(P, M, E),
    }
    evals = []
    for name, pol in policies.items():
        evals.append({"policy": name, **ips(test, pol), **true_value(test, pol)})
    evals = pd.DataFrame(evals)
    mix = pd.DataFrame({k: pd.Series(v).value_counts(normalize=True) for k, v in policies.items()}).fillna(0)

    # monitoring: weekly accept rate on the exploration slice vs prediction, plus drift
    test["week"] = test.session_date.dt.to_period("W").dt.start_time
    weekly = test.groupby("week").agg(actual=("accepted", "mean"), predicted=("p_model", "mean"),
                                      sessions=("accepted", "size")).reset_index()
    drift = psi_table(train, test, ["tier", "haul", "cabin", "fare_family", "days_to_departure",
                                    "past_ancillary_spend", "premium_load_factor", "device"])

    result = {
        "overall": {"auc": roc_auc_score(test.accepted, test.p_model),
                    "ece": expected_calibration_error(test.accepted.values, test.p_model.values)},
        "per_offer": per_offer,
        "evals": evals,
        "mix": mix,
        "calibration": calibration_table(test.accepted.values, test.p_model.values),
        "weekly": weekly,
        "drift": drift,
        "n": {"train": len(train), "test": len(test)},
        "sample_rows": df.head(200),
    }
    joblib.dump(clf, ART / "model.joblib")
    joblib.dump(result, ART / "results.joblib")
    if verbose:
        print("P2 offers", result["overall"])
        print(evals.round(2).to_string())
    return result


if __name__ == "__main__":
    run()
