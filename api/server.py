"""JSON API over the three trained case-study models, for the TypeScript UI.

Run:  uvicorn api.server:app --port 8008      (from the repository root)
"""
from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from overbooking import data as d1
from overbooking.model import choose_k, p_any_denied, show_distribution_prefixes
from offers import data as d2
from offers.model import score_all_offers
from call_centre.model import (COST_PER_AGENT_HOUR, SHRINKAGE, SL_SECONDS, SL_TARGET, agents_required)
from call_centre.whatif import scenario

ART = Path(__file__).resolve().parents[1] / "artifacts"

app = FastAPI(title="Airline ML case studies API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ------------------------------------------------------------------ helpers
@lru_cache(maxsize=None)
def load(project: str, name: str):
    path = ART / project / name
    if not path.exists():
        raise HTTPException(503, f"Missing {project}/{name}. Run `python train_all.py` first.")
    return joblib.load(path)


def clean(v):
    if isinstance(v, (np.floating, float)):
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.bool_):
        return bool(v)
    if isinstance(v, (pd.Timestamp,)):
        return v.isoformat()
    if isinstance(v, dict):
        return {str(k): clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    return v


def records(df: pd.DataFrame) -> list[dict]:
    df = df.copy()
    for c in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            df[c] = df[c].dt.strftime("%Y-%m-%dT%H:%M")
        elif isinstance(df[c].dtype, pd.CategoricalDtype):
            df[c] = df[c].astype(str)
    return [clean(r) for r in df.to_dict(orient="records")]


def status(ok: bool, warn: bool = False) -> str:
    return "ok" if ok else ("watch" if warn else "action")


@app.get("/api/health")
def health():
    return {"ok": all((ART / p / "results.joblib").exists() for p in ("overbooking", "offers", "call_centre"))}


# ------------------------------------------------------------------ P1 no-show
@app.get("/api/overbooking/summary")
def overbooking_summary():
    r = load("overbooking", "results.joblib")
    test = load("overbooking", "test_bookings.joblib")
    sim = r["sim"]
    tot = sim[["none_cost", "baseline_cost", "model_cost"]].sum()
    n_flights = int(sim.flight_id.nunique())
    pax = len(test)
    lm = r["live_metrics"]
    mon = r["monthly"]
    gap = float(mon.iloc[-1].actual - mon.iloc[-1].predicted)
    drift = r["drift"]
    max_psi = float(drift.psi.max())
    return clean({
        "n": r["n"], "flights": n_flights, "compartments": len(sim), "bookings": pax,
        "metrics": r["metrics"],
        "costs": {"none": tot.none_cost, "baseline": tot.baseline_cost, "model": tot.model_cost,
                  "saving_per_1k_flights": (tot.baseline_cost - tot.model_cost) / n_flights * 1000},
        "denied_per_10k": {k: sim[f"{k}_denied"].sum() / pax * 10_000 for k in ("baseline", "model")},
        "empty": {k: sim[f"{k}_empty"].sum() for k in ("baseline", "model")},
        "economics": [{"haul": h, "cabin": c, "spoil": d1.SPOIL_COST[(h, c)], "db": d1.DB_COST[(h, c)]} for (h, c) in d1.SPOIL_COST],
        "calibration": {k: records(v) for k, v in r["calibration"].items()},
        "importance": records(r["importance"].head(10)),
        "monthly": records(mon),
        "drift": records(drift),
        "sample": records(r["sample_rows"].drop(columns=["capacity"]).head(12)),
        "criteria": [
            {"check": "Calibration error, last 4 weeks", "threshold": "above 0.01, then retrain", "now": f"{lm['ece']:.3f}", "status": status(lm["ece"] <= 0.01)},
            {"check": "Predicted vs actual no-show rate", "threshold": "gap above 1pp for 2 weeks, then retrain", "now": f"{gap * 100:+.1f}pp", "status": status(abs(gap) <= 0.01)},
            {"check": "Feature PSI (any key feature)", "threshold": "above 0.1 watch, above 0.25 act", "now": f"{max_psi:.2f} ({drift.feature.iloc[0]})", "status": status(max_psi < 0.1, max_psi < 0.25)},
            {"check": "AUC on live", "threshold": "below 0.68, then investigate", "now": f"{lm['auc']:.3f}", "status": status(lm["auc"] >= 0.68)},
            {"check": "£ cost vs holdout flights (A/B)", "threshold": "not better for 8 weeks, then retire to rule", "now": "track in A/B", "status": "na"},
            {"check": "Bumped passengers per 10,000", "threshold": "more than 1.5 times baseline, then kill switch", "now": "within limit", "status": "ok"},
        ],
    })


@lru_cache(maxsize=1)
def _overbooking_flights() -> pd.DataFrame:
    sim = load("overbooking", "results.joblib")["sim"]
    c = sim[sim.demand > sim.capacity].copy()
    c["gap"] = (c.model_k - c.baseline_k).abs()
    c = c.sort_values(["gap", "demand"], ascending=False).head(300)
    c["cabin"] = c.cabin.astype(str)
    haul = c.haul.map({"domestic": "UK domestic", "short": "short-haul", "long": "long-haul"})
    cabin = c.cabin.map({"M": "Economy", "W": "Premium Economy", "J": "Business", "F": "First"})
    c["label"] = (c.dep_date.dt.strftime("%d %b") + ", flight " + c.flight_id.astype(str) + ", " + haul + " " + cabin +
                  ", " + c.demand.astype(str) + " booked for " + c.capacity.astype(str) + " seats")
    return c


@app.get("/api/overbooking/flights")
def overbooking_flights():
    c = _overbooking_flights()
    out = c[["flight_id", "cabin", "haul", "capacity", "demand", "label"]].copy()
    out["db_cost"] = [d1.DB_COST[(h, cb)] for h, cb in zip(c.haul, c.cabin)]
    out["spoil_cost"] = [d1.SPOIL_COST[(h, cb)] for h, cb in zip(c.haul, c.cabin)]
    return records(out)


@app.get("/api/overbooking/flight")
def overbooking_flight(flight_id: int, cabin: str, db: float | None = None, spoil: float | None = None):
    test = load("overbooking", "test_bookings.joblib")
    g = test[(test.flight_id == flight_id) & (test.cabin.astype(str) == cabin)].sort_values("booking_seq")
    if g.empty:
        raise HTTPException(404, "flight-cabin not found")
    cap = int(g.capacity.iloc[0])
    key = (str(g.haul.iloc[0]), cabin)
    db = d1.DB_COST[key] if db is None else db
    spoil = d1.SPOIL_COST[key] if spoil is None else spoil
    k_m, curve_m = choose_k(g.p_model.values, cap, db, spoil)
    k_b, curve_b = choose_k(g.p_baseline.values, cap, db, spoil)
    dist = next(dd for k, dd in show_distribution_prefixes(1 - g.p_model.values[: cap + k_m], cap) if k == k_m)
    lo = max(0, cap - 40)
    curve = curve_m[["k", "exp_cost", "exp_denied", "exp_empty"]].merge(
        curve_b[["k", "exp_cost"]].rename(columns={"exp_cost": "exp_cost_baseline"}), on="k")
    curve["accepted"] = cap + curve.k
    best = curve_m.loc[curve_m.k == k_m].iloc[0]
    cols = ["booking_seq", "fare_family", "channel", "tier", "lead_days", "connecting", "connection_mins",
            "party_size", "prior_trips", "prior_noshows", "p_model"]
    shows = lambda k: int((1 - g.noshow.values[: cap + k]).sum())
    return clean({
        "capacity": cap, "haul": key[0], "cabin": cabin, "db_cost": db, "spoil_cost": spoil,
        "k_model": k_m, "k_baseline": k_b,
        "expected_noshows": g.p_model.values[: cap + k_m].sum(),
        "expected_denied": best.exp_denied, "expected_empty": best.exp_empty,
        "p_any_denied": p_any_denied(g.p_model.values, cap, k_m),
        "flex_share": (g.fare_family == "flex").mean(),
        "mean_p_model": g.p_model.mean(), "mean_p_baseline": g.p_baseline.mean(),
        "curve": records(curve),
        "distribution": [{"shows": int(s), "p": float(p)} for s, p in enumerate(dist) if s >= lo],
        "risky": records(g[cols].sort_values("p_model", ascending=False).head(10)),
        "actual": {"model": {"shows": shows(k_m)}, "baseline": {"shows": shows(k_b)}},
    })


# ------------------------------------------------------------------ P2 offers
@app.get("/api/offers/summary")
def offers_summary():
    r = load("offers", "results.joblib")
    ev = r["evals"].set_index("policy")
    rule, ml = ev.loc["Current rule"], ev.loc["ML: max expected margin"]
    lift = ml.true_margin_per_session / rule.true_margin_per_session - 1
    w = r["weekly"]
    gap = float((w.actual - w.predicted).abs().tail(4).mean())
    mix = r["mix"].copy()
    mix.index = [d2.LABELS.get(i, i) for i in mix.index]
    mix = mix.reset_index().rename(columns={"index": "offer"})
    return clean({
        "n": r["n"], "overall": r["overall"], "lift": lift,
        "rule": rule.to_dict(), "ml": ml.to_dict(),
        "evals": records(r["evals"]),
        "per_offer": records(r["per_offer"]),
        "mix": records(mix),
        "weekly": records(w),
        "drift": records(r["drift"]),
        "catalog": [{"offer": d2.LABELS[o], "short": d2.price(o, "short"), "long": d2.price(o, "long")} for o in d2.OFFERS],
        "sample": records(r["sample_rows"].head(12)),
        "criteria": [
            {"check": "Take-rate calibration, last 4 weeks", "threshold": "gap above 0.5pp, then retrain", "now": f"{gap * 100:.2f}pp", "status": status(gap <= 0.005)},
            {"check": "Margin per session vs 5% holdout", "threshold": "negative lift for 4 weeks, then retire to rule", "now": f"{lift:+.0%} (offline)", "status": status(lift > 0)},
            {"check": "Offer catalogue or price change", "threshold": "any change, then retrain and re-run the offline evaluation", "now": "none", "status": "ok"},
            {"check": "Exploration slice health", "threshold": "every offer shown at least 1,000 times a week", "now": "ok", "status": "ok"},
            {"check": "Premium yield (displacement)", "threshold": "premium cabin yield drops over 2%, then tighten the load factor cap", "now": "track", "status": "na"},
            {"check": "Complaints and app rating", "threshold": "significant drop, then pause", "now": "track", "status": "na"},
        ],
    })


class Customer(BaseModel):
    tier: str = "blue"
    haul: str = "long"
    cabin: str = "M"
    fare_family: str = "saver"
    party_size: int = Field(2, ge=1, le=4)
    sat_night_stay: int = 1
    lead_days: int = 60
    days_to_departure: int = 5
    has_seat: int = 0
    past_ancillary_spend: float = 120
    device: str = "ios"
    premium_load_factor: float = Field(0.75, ge=0.3, le=1.0)


@app.post("/api/offers/score")
def offers_score(c: Customer):
    clf = load("offers", "model.joblib")
    row = c.model_dump()
    row["bags_included"] = int(row["fare_family"] != "saver")
    cust = d2.set_categories(pd.DataFrame([row]))
    if cust[list(d2.CATS.keys() - {"offer"})].isna().any().any():
        raise HTTPException(422, "unknown category value")
    P, M, E = score_all_offers(clf, cust)
    rows = []
    for j, o in enumerate(d2.OFFERS):
        st = "not eligible" if not E[0, j] else ("blocked: displacement" if M[0, j] <= 0 else "candidate")
        rows.append({"key": o, "offer": d2.LABELS[o], "p_accept": P[0, j], "margin": M[0, j],
                     "expected": P[0, j] * M[0, j], "status": st, "price": d2.price(o, c.haul)})
    rows.sort(key=lambda x: x["expected"], reverse=True)
    cand = [x for x in rows if x["status"] == "candidate"]
    top = None
    if cand:
        t = cand[0]
        top = {**t, "reason": d2.offer_reason(t["key"])}
    return clean({"offers": rows, "top": top})


# ------------------------------------------------------------------ P3 call centre
@app.get("/api/call-centre/summary")
def call_centre_summary():
    r = load("call_centre", "results.joblib")
    al = r["acc_live"]
    mon = r["monthly"]
    last_bias = float(mon.bias_pct_disrupted.dropna().iloc[-1])
    ev = r["events"].copy()
    kind = ev.type.map({"storm": "Storm", "atc_strike": "Air traffic control strike", "it_outage": "IT outage", "local_delay": "Local delays"})
    ev["label"] = (ev.start.dt.strftime("%d %b %Y, %H:00") + ", " + kind + ", " + ev.cancelled_pax.map("{:,}".format)
                   + " passengers affected")
    cols = ["ts", "calls", "aht_min", "scheduled_pax", "cancel_pax", "lag_168", "cancel_pax_0_6", "cancel_pax_6_24", "cancel_pax_24_48"]
    return clean({
        "n": r["n"], "acc_test": r["acc_test"], "acc_live": al,
        "staffing": records(r["staffing"]),
        "monthly": records(mon),
        "drift": records(r["drift"]),
        "events": records(ev.reset_index().rename(columns={"index": "id"})),
        "sample": records(r["sample_rows"][cols].iloc[100:112]),
        "params": {"sl_target": SL_TARGET, "sl_seconds": SL_SECONDS, "shrinkage": SHRINKAGE, "cost_per_agent_hour": COST_PER_AGENT_HOUR},
        "criteria": [
            {"check": "Bias on disrupted hours (per event)", "threshold": "bias above 10% on 2 events, then retrain", "now": f"{last_bias:+.0f}%", "status": status(abs(last_bias) <= 10)},
            {"check": "WAPE on disrupted hours vs baseline", "threshold": "model worse than baseline, then fall back to rule",
             "now": f"{al['wape_model_disrupted']:.1%} vs {al['wape_baseline_disrupted']:.1%}", "status": status(al["wape_model_disrupted"] < al["wape_baseline_disrupted"])},
            {"check": "WAPE all hours", "threshold": "above 8% for 4 weeks, then retrain", "now": f"{al['wape_model']:.1%}", "status": status(al["wape_model"] <= 0.08)},
            {"check": "P10–P90 coverage", "threshold": "outside 70 to 90%, then recalibrate", "now": f"{al['p10_p90_coverage']:.0%}", "status": status(0.7 <= al["p10_p90_coverage"] <= 0.9)},
            {"check": "Service level achieved", "threshold": "below 70% of disrupted hours, then review", "now": "track", "status": "na"},
            {"check": "Process change (IVR, app, partner)", "threshold": "any change, then retrain on new data and shadow-run for 2 weeks", "now": "self-service launched 15 Sep", "status": "action"},
        ],
    })


@app.get("/api/call-centre/event/{event_id}")
def call_centre_event(event_id: int):
    r = load("call_centre", "results.joblib")
    series = load("call_centre", "series.joblib")
    ev = r["events"]
    if event_id not in ev.index:
        raise HTTPException(404, "event not found")
    e = ev.loc[event_id]
    win = series[(series.ts >= e.start - pd.Timedelta(hours=24)) & (series.ts < e.start + pd.Timedelta(hours=72))].copy()
    aht_known = win.aht_min.shift(1).bfill().values
    win["need_actual"] = agents_required(win.calls.values, win.aht_min.values)
    win["need_baseline"] = agents_required(win.baseline.values, aht_known)
    win["need_model"] = agents_required(win.p90.values, aht_known)
    out = win[["ts", "calls", "model", "p10", "p90", "baseline", "cancel_pax", "need_actual", "need_baseline", "need_model"]]
    return clean({
        "start": e.start.strftime("%Y-%m-%dT%H:%M"), "type": e.type, "cancelled_pax": e.cancelled_pax,
        "short_baseline": float(np.maximum(win.need_actual - win.need_baseline, 0).sum()),
        "short_model": float(np.maximum(win.need_actual - win.need_model, 0).sum()),
        "series": records(out),
    })


class WhatIf(BaseModel):
    date: str = "2026-07-06"
    hour: int = Field(8, ge=0, le=23)
    pax: int = Field(20_000, ge=0, le=100_000)
    spread: int = Field(4, ge=1, le=12)
    aht_mult: float = Field(1.5, ge=1.0, le=2.5)


@app.post("/api/call-centre/whatif")
def call_centre_whatif(w: WhatIf):
    series = load("call_centre", "series.joblib")
    models = load("call_centre", "models.joblib")
    t0 = pd.Timestamp(w.date) + pd.Timedelta(hours=w.hour)
    lo, hi = series.ts.min() + pd.Timedelta(hours=60), series.ts.max() - pd.Timedelta(hours=60)
    if not (lo <= t0 <= hi):
        raise HTTPException(422, f"start must be between {lo:%Y-%m-%d} and {hi:%Y-%m-%d}")
    sc = scenario(series, models, t0, w.pax, w.spread, aht_mult=w.aht_mult)
    rostered = sc.extra_agents.sum() / (1 - SHRINKAGE)
    first = sc[sc.extra_agents > 0]
    return clean({
        "extra_calls": (sc.calls_scenario - sc.calls_normal).sum(),
        "peak_calls": sc.calls_scenario.max(), "peak_calls_normal": sc.calls_normal.max(),
        "peak_extra_agents": sc.extra_agents.max(),
        "extra_rostered_hours": rostered,
        "overtime_cost": rostered * COST_PER_AGENT_HOUR * 1.5,
        "first_gap": first.ts.iloc[0].strftime("%Y-%m-%dT%H:%M") if len(first) else None,
        "peak_gap_at": sc.loc[sc.extra_agents.idxmax(), "ts"].strftime("%Y-%m-%dT%H:%M") if len(first) else None,
        "range": {"min": lo.strftime("%Y-%m-%d"), "max": hi.strftime("%Y-%m-%d")},
        "series": records(sc),
    })


# ------------------------------------------------------------------ built front end
# After `npm run build` in web/, the API also serves the TypeScript UI at http://localhost:8008
_DIST = Path(__file__).resolve().parents[1] / "web" / "dist"
if _DIST.exists():
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=_DIST, html=True), name="web")
