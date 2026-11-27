"""Synthetic hourly call-centre data with disruption events.

Calls = normal seasonal demand (hour-of-day x day-of-week x month, plus growth)
      + disruption surge driven by passengers on cancelled / heavily delayed
        flights, which decays over ~2 days after the cancellation.

Disruption events (storms, ATC strikes, IT outages) are what break the usual
"same hour last week" forecast; that is the gap the model has to close.
Cancellations are known to the Operations Control Centre when they are
announced, which is usually a few hours before the flights would have departed,
so they can be used as forecast inputs.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

EVENT_TYPES = {
    # name: (prob per day, cancelled pax range, avg handle-time multiplier)
    "storm": (0.025, (6_000, 30_000), 1.5),
    "atc_strike": (0.010, (10_000, 40_000), 1.6),
    "it_outage": (0.006, (15_000, 60_000), 1.8),
    "local_delay": (0.08, (1_000, 5_000), 1.2),
}

SELF_SERVICE_LAUNCH = pd.Timestamp("2026-09-15")

# share of affected passengers who call, by hours since cancellation
DECAY_HOURS = 60

FEATURES = [
    "hour", "dow", "month", "is_holiday", "scheduled_pax", "lag_168", "lag_336",
    "cancel_pax_0_6", "cancel_pax_6_24", "cancel_pax_24_48", "cancel_pax_next_12", "cancel_pax_lag168_48h",
    "event_it", "event_strike",
]


def _response_curve():
    h = np.arange(DECAY_HOURS)
    curve = (h + 1) ** 0.6 * np.exp(-h / 9)  # rises over the first few hours, then decays
    return curve / curve.sum()


def generate(seed: int = 3, start="2024-06-01", end="2026-11-30") -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, end, freq="h", inclusive="left")
    n = len(idx)
    df = pd.DataFrame({"ts": idx})
    df["hour"], df["dow"], df["month"] = idx.hour, idx.dayofweek, idx.month
    df["date"] = idx.normalize()
    hols = pd.to_datetime(["2024-08-26", "2024-12-25", "2024-12-26", "2025-01-01", "2025-04-18", "2025-04-21",
                           "2025-05-05", "2025-05-26", "2025-08-25", "2025-12-25", "2025-12-26", "2026-01-01",
                           "2026-04-03", "2026-04-06", "2026-05-04", "2026-05-25", "2026-08-31"])
    df["is_holiday"] = df.date.isin(hols).astype(int)

    # ---- baseline demand
    hour_shape = np.array([0.15, 0.1, 0.08, 0.08, 0.12, 0.3, 0.6, 0.9, 1.1, 1.2, 1.2, 1.15,
                           1.1, 1.1, 1.05, 1.0, 1.0, 0.95, 0.85, 0.75, 0.6, 0.45, 0.32, 0.2])
    dow_shape = np.array([1.15, 1.05, 1.0, 1.0, 1.05, 0.8, 0.85])
    month_shape = np.array([0.95, 0.9, 0.95, 1.0, 1.05, 1.1, 1.2, 1.2, 1.05, 1.0, 0.95, 1.05])
    days_since = (df.ts - df.ts.min()).dt.days.values
    growth = 1 + 0.06 * days_since / 365
    df["scheduled_pax"] = np.round(110_000 * month_shape[df.month - 1] * (0.97 + 0.06 * rng.random(n)) * growth, -2)
    base = 420 * hour_shape[df.hour] * dow_shape[df.dow] * month_shape[df.month - 1] * growth * (1 - 0.3 * df.is_holiday)

    # ---- disruption events
    curve = _response_curve()
    surge = np.zeros(n + DECAY_HOURS)
    cancel_pax = np.zeros(n + DECAY_HOURS)
    aht_mult = np.ones(n + DECAY_HOURS)
    event_it = np.zeros(n + DECAY_HOURS)
    event_strike = np.zeros(n + DECAY_HOURS)
    events = []
    for day_start in range(0, n, 24):
        for etype, (p, (lo, hi), aht) in EVENT_TYPES.items():
            if rng.random() < p:
                t0 = day_start + int(rng.integers(5, 20))
                pax = int(rng.uniform(lo, hi))
                spread = int(rng.integers(3, 12))  # cancellations rolled out over a few hours
                per_hour = pax / spread
                call_rate = rng.uniform(0.25, 0.40)
                # structural break: self-service rebooking in the app launches mid-Sep 2026,
                # so fewer disrupted passengers need to phone
                rate = call_rate * (0.5 if idx[min(t0, n - 1)] >= SELF_SERVICE_LAUNCH else 1.0)
                for k in range(spread):
                    t = t0 + k
                    if t >= n:
                        break
                    cancel_pax[t] += per_hour
                    surge[t: t + DECAY_HOURS] += per_hour * rate * curve
                    aht_mult[t: t + 36] = np.maximum(aht_mult[t: t + 36], aht)
                    if etype == "it_outage":
                        event_it[t: t + 24] = 1
                    if etype == "atc_strike":
                        event_strike[t: t + 24] = 1
                events.append({"start": idx[min(t0, n - 1)], "type": etype, "cancelled_pax": pax})

    calls = rng.poisson(base + surge[:n])
    df["calls"] = calls
    df["cancel_pax"] = cancel_pax[:n].round()
    df["aht_min"] = np.round(7.5 * aht_mult[:n] * rng.uniform(0.95, 1.05, n), 2)
    df["event_it"] = event_it[:n]
    df["event_strike"] = event_strike[:n]

    # ---- features (all known at forecast time, assuming a <=6h-ahead staffing call
    #      and cancellations announced up to 12h ahead)
    cp = df.cancel_pax
    df["cancel_pax_0_6"] = cp.rolling(6, min_periods=1).sum()
    df["cancel_pax_6_24"] = cp.shift(6).rolling(18, min_periods=1).sum().fillna(0)
    df["cancel_pax_24_48"] = cp.shift(24).rolling(24, min_periods=1).sum().fillna(0)
    df["cancel_pax_next_12"] = cp[::-1].rolling(12, min_periods=1).sum()[::-1].shift(-1).fillna(0)
    df["lag_168"] = df.calls.shift(168)
    df["lag_336"] = df.calls.shift(336)
    # was last week's same hour itself disrupted? (tells the model to discount lag_168)
    df["cancel_pax_lag168_48h"] = cp.shift(168).rolling(48, min_periods=1).sum().fillna(0)
    df = df.dropna().reset_index(drop=True)
    return df, pd.DataFrame(events)
