"""Monitoring helpers shared by all three projects.

Every project ends with the same question: how do we know the model is still
earning its keep, and when do we switch it off? These helpers give the numbers
behind that answer.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def psi(expected: np.ndarray | pd.Series, actual: np.ndarray | pd.Series, bins: int = 10) -> float:
    """Population Stability Index between a reference sample and a recent sample.

    Rule of thumb: < 0.1 stable, 0.1-0.25 watch, > 0.25 investigate / retrain.
    Works for numeric and categorical inputs.
    """
    expected = pd.Series(expected).reset_index(drop=True)
    actual = pd.Series(actual).reset_index(drop=True)

    if expected.dtype == object or str(expected.dtype) == "category" or expected.nunique() <= 12:
        cats = sorted(set(expected.astype(str)) | set(actual.astype(str)))
        e = expected.astype(str).value_counts(normalize=True).reindex(cats, fill_value=0).values
        a = actual.astype(str).value_counts(normalize=True).reindex(cats, fill_value=0).values
    else:
        edges = np.unique(np.quantile(expected, np.linspace(0, 1, bins + 1)))
        edges[0], edges[-1] = -np.inf, np.inf
        e = np.histogram(expected, edges)[0] / len(expected)
        a = np.histogram(actual, edges)[0] / len(actual)

    e = np.clip(e, 1e-4, None)
    a = np.clip(a, 1e-4, None)
    return float(np.sum((a - e) * np.log(a / e)))


def psi_table(reference: pd.DataFrame, recent: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    rows = []
    for c in columns:
        v = psi(reference[c], recent[c])
        status = "stable" if v < 0.1 else ("watch" if v < 0.25 else "ALERT")
        rows.append({"feature": c, "psi": round(v, 3), "status": status})
    return pd.DataFrame(rows).sort_values("psi", ascending=False).reset_index(drop=True)


def calibration_table(y_true: np.ndarray, y_prob: np.ndarray, bins: int = 10) -> pd.DataFrame:
    """Predicted vs observed rate by predicted-probability decile."""
    df = pd.DataFrame({"y": y_true, "p": y_prob})
    df["bin"] = pd.qcut(df["p"], q=bins, duplicates="drop")
    out = df.groupby("bin", observed=True).agg(predicted=("p", "mean"), observed=("y", "mean"), n=("y", "size"))
    return out.reset_index(drop=True)


def expected_calibration_error(y_true: np.ndarray, y_prob: np.ndarray, bins: int = 10) -> float:
    t = calibration_table(y_true, y_prob, bins)
    return float(np.sum(t["n"] * (t["predicted"] - t["observed"]).abs()) / t["n"].sum())


def wape(actual: np.ndarray, forecast: np.ndarray) -> float:
    """Weighted absolute percentage error: sum|a-f| / sum|a|."""
    actual = np.asarray(actual, dtype=float)
    forecast = np.asarray(forecast, dtype=float)
    return float(np.abs(actual - forecast).sum() / np.abs(actual).sum())
