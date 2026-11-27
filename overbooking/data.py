"""Synthetic booking data for the no-show / overbooking case.

One row per booked passenger in a flight compartment (cabin), with the features
a revenue-management system would have at the overbooking decision point
(roughly T-3 days), and the outcome: did the passenger show up?

The generator has a hidden "true" no-show model so we can check whether the ML
model recovers it. It also plants a drift event: from September 2026 a new OTA
partnership raises the OTA share and OTA no-show behaviour. The monitoring tab
should catch that.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ROUTES = {
    "domestic": ["EDI", "GLA", "BHD", "ABZ"],
    "short": ["CDG", "AMS", "FRA", "MAD", "FCO", "DUB", "GVA", "ATH"],
    "long": ["JFK", "BOS", "DXB", "SIN", "JNB", "HKG", "LAX", "YYZ"],
}

CAPACITY = {
    "domestic": {"J": 24, "M": 150},
    "short": {"J": 24, "M": 150},
    "long": {"F": 8, "J": 48, "W": 40, "M": 120},
}

# Economics per (haul, cabin): marginal fare of the last seat (cost of an empty
# seat) and the all-in cost of denying boarding (compensation, rebooking, hotel,
# goodwill). Illustrative numbers in GBP.
SPOIL_COST = {
    ("domestic", "M"): 90, ("domestic", "J"): 250,
    ("short", "M"): 110, ("short", "J"): 300,
    ("long", "M"): 400, ("long", "W"): 800, ("long", "J"): 2200, ("long", "F"): 4000,
}
DB_COST = {
    ("domestic", "M"): 400, ("domestic", "J"): 700,
    ("short", "M"): 450, ("short", "J"): 800,
    ("long", "M"): 900, ("long", "W"): 1400, ("long", "J"): 3500, ("long", "F"): 6000,
}

FEATURES = [
    "haul", "cabin", "fare_family", "channel", "tier", "lead_days", "connecting",
    "connection_mins", "party_size", "sat_night_stay", "dep_hour", "dow", "month",
    "prior_trips", "prior_noshows",
]
CATEGORICAL = ["haul", "cabin", "fare_family", "channel", "tier"]

DRIFT_START = pd.Timestamp("2026-09-01")


def _sigmoid(x):
    return 1 / (1 + np.exp(-x))


def generate(seed: int = 7, start="2025-01-01", end="2026-10-31", flights_per_day: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    days = pd.date_range(start, end, freq="D")
    rows = []
    flight_id = 0

    for day in days:
        for _ in range(flights_per_day):
            haul = rng.choice(["domestic", "short", "long"], p=[0.2, 0.45, 0.35])
            dest = rng.choice(ROUTES[haul])
            dep_hour = int(rng.choice([7, 9, 12, 15, 18, 21] if haul != "long" else [9, 11, 14, 16, 19, 22]))
            flight_id += 1
            drift = day >= DRIFT_START
            # flight-level mix shock (conferences, school holidays, events): this is the
            # variation a route-average baseline cannot see but a passenger model can
            flight_shock = rng.uniform(-0.25, 0.35)
            hour_effect = 0.15 if dep_hour in (7, 9, 18) else -0.05

            for cabin, cap in CAPACITY[haul].items():
                # demand pool: bookings in the order they arrived
                n = int(cap * rng.uniform(0.85, 1.3))
                biz_p = {"F": 0.6, "J": 0.7, "W": 0.35, "M": 0.25}[cabin]
                biz_p += (0.1 if day.dayofweek in (0, 4) else 0) + flight_shock + hour_effect
                biz_p = float(np.clip(biz_p, 0.02, 0.98))
                biz = rng.random(n) < biz_p

                lead = np.where(biz, rng.exponential(12, n), rng.exponential(55, n)).round().astype(int) + 3
                if cabin == "M":
                    ff_p = np.where(biz[:, None], [0.25, 0.4, 0.35], [0.6, 0.32, 0.08])
                elif cabin in ("W", "J"):
                    ff_p = np.where(biz[:, None], [0.0, 0.45, 0.55], [0.0, 0.75, 0.25])
                else:
                    ff_p = np.tile([0.0, 0.3, 0.7], (n, 1))
                u = rng.random(n)
                fare_family = np.where(u < ff_p[:, 0], "saver", np.where(u < ff_p[:, 0] + ff_p[:, 1], "standard", "flex"))

                ota_share = 0.25 if drift else 0.10
                ch_leisure = [0.45, 0.25, 0.0, ota_share, 0.05]
                ch_leisure[0] = 1 - sum(ch_leisure[1:])
                ch_biz = [0.25, 0.15, 0.5, ota_share / 2, 0.05]
                ch_biz[0] = 1 - sum(ch_biz[1:])
                chans = np.array(["web", "app", "tmc", "ota", "call_centre"])
                channel = np.where(biz, rng.choice(chans, n, p=ch_biz), rng.choice(chans, n, p=ch_leisure))

                tier_p_b = [0.25, 0.25, 0.2, 0.18, 0.12]
                tier_p_l = [0.6, 0.25, 0.08, 0.05, 0.02]
                tiers = np.array(["none", "blue", "bronze", "silver", "gold"])
                tier = np.where(biz, rng.choice(tiers, n, p=tier_p_b), rng.choice(tiers, n, p=tier_p_l))

                conn_p = {"domestic": 0.45, "short": 0.2, "long": 0.35}[haul]
                connecting = rng.random(n) < conn_p
                connection_mins = np.where(connecting, rng.integers(60, 300, n), 0)
                party = np.where(biz, 1, rng.choice([1, 2, 3, 4], n, p=[0.35, 0.4, 0.12, 0.13]))
                sat_night = np.where(biz, rng.random(n) < 0.15, rng.random(n) < 0.8)

                # hidden individual propensity also drives booking history
                indiv = rng.normal(0, 0.6, n)
                prior_trips = rng.poisson(np.select([tier == t for t in tiers], [1, 3, 6, 12, 25]))
                hist_p = _sigmoid(-2.6 + indiv + 0.5 * biz)
                prior_noshows = rng.binomial(prior_trips, hist_p)

                logit = (
                    -3.1
                    + np.select([fare_family == "flex", fare_family == "standard"], [1.3, 0.4], 0)
                    + 0.5 * biz
                    + np.select([channel == "tmc", channel == "ota", channel == "app"], [0.4, 0.2, -0.25], 0)
                    + (0.9 * ((channel == "ota") & (day >= DRIFT_START)))  # drift: new OTA partner's "hold" fares
                    + 0.45 * connecting + 0.6 * (connecting & (connection_mins < 80))
                    + 0.006 * np.minimum(lead, 200) * (~biz)
                    - 0.18 * (party - 1)
                    + np.select([tier == "gold", tier == "silver"], [0.35, 0.2], 0)
                    + 0.35 * (dep_hour <= 7)
                    - 0.3 * sat_night
                    + indiv
                )
                noshow = rng.random(n) < _sigmoid(logit)

                order = np.argsort(-lead, kind="stable")  # earliest bookings first
                for i, j in enumerate(order):
                    rows.append((
                        flight_id, day, dest, haul, cabin, cap, i, fare_family[j], channel[j], tier[j],
                        lead[j], bool(connecting[j]), int(connection_mins[j]), int(party[j]), bool(sat_night[j]),
                        dep_hour, day.dayofweek, day.month, int(prior_trips[j]), int(prior_noshows[j]),
                        int(noshow[j]),
                    ))

    df = pd.DataFrame(rows, columns=[
        "flight_id", "dep_date", "dest", "haul", "cabin", "capacity", "booking_seq", "fare_family", "channel", "tier",
        "lead_days", "connecting", "connection_mins", "party_size", "sat_night_stay", "dep_hour", "dow", "month",
        "prior_trips", "prior_noshows", "noshow",
    ])
    for c in CATEGORICAL:
        df[c] = df[c].astype("category")
    df["connecting"] = df["connecting"].astype(int)
    df["sat_night_stay"] = df["sat_night_stay"].astype(int)
    return df
