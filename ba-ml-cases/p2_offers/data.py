"""Synthetic app-session data for the upgrade / ancillary offer case.

Each row is one "Manage my booking" session in the app where exactly one offer
card was shown. The logging policy is the current business rule 80% of the time
and a uniformly random eligible offer 20% of the time (an exploration slice).
Because the propensity of each shown offer is recorded, we can evaluate a new
policy offline with inverse propensity scoring (IPS) before any A/B test.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

OFFERS = ["seat_xl", "bag", "lounge", "fast_track", "upgrade_W", "upgrade_J"]
LABELS = {
    "seat_xl": "Extra-legroom seat",
    "bag": "Extra checked bag",
    "lounge": "Lounge pass",
    "fast_track": "Fast Track security",
    "upgrade_W": "Upgrade to Premium Economy",
    "upgrade_J": "Upgrade to Business",
}
EXPLORE = 0.20

CUSTOMER_FEATURES = [
    "tier", "haul", "cabin", "fare_family", "party_size", "sat_night_stay", "lead_days",
    "days_to_departure", "has_seat", "bags_included", "past_ancillary_spend", "device",
    "premium_load_factor",
]
MODEL_FEATURES = CUSTOMER_FEATURES + ["offer", "price"]
CATEGORICAL = ["tier", "haul", "cabin", "fare_family", "device", "offer"]
CATS = {
    "tier": ["none", "blue", "bronze", "silver", "gold"],
    "haul": ["short", "long"],
    "cabin": ["M", "W", "J"],
    "fare_family": ["saver", "standard", "flex"],
    "device": ["ios", "android"],
    "offer": OFFERS,
}


def set_categories(df: pd.DataFrame) -> pd.DataFrame:
    for col, cats in CATS.items():
        if col in df:
            df[col] = pd.Categorical(df[col].astype(str), categories=cats)
    return df


def eligibility_matrix(c: pd.DataFrame) -> np.ndarray:
    """Vectorised version of eligible(): boolean matrix (n_customers x n_offers)."""
    tier, cabin, haul = c.tier.astype(str).values, c.cabin.astype(str).values, c.haul.astype(str).values
    lounge_access = np.isin(tier, ["silver", "gold"]) | (cabin == "J")
    cols = {
        "seat_xl": c.has_seat.values == 0,
        "bag": cabin != "J",
        "lounge": ~lounge_access,
        "fast_track": ~lounge_access,
        "upgrade_W": (haul == "long") & (cabin == "M"),
        "upgrade_J": np.isin(cabin, ["M", "W"]) & ~((haul != "long") & (cabin == "W")),
    }
    return np.column_stack([cols[o] for o in OFFERS])


def _sigmoid(x):
    return 1 / (1 + np.exp(-x))


def price(offer: str, haul: str) -> float:
    long = haul == "long"
    return {
        "seat_xl": 90 if long else 40,
        "bag": 65 if long else 30,
        "lounge": 60 if long else 40,
        "fast_track": 12 if long else 10,
        "upgrade_W": 350,
        "upgrade_J": 950 if long else 140,
    }[offer]


def margin(offer: str, haul: str, premium_lf: float) -> float:
    """Contribution margin of a sale. Upgrades carry a displacement cost: if the
    premium cabin is likely to sell out, the upgraded seat could have been sold."""
    p = price(offer, haul)
    if offer in ("upgrade_W", "upgrade_J"):
        fare_delta = {"upgrade_W": 700, "upgrade_J": 2600 if haul == "long" else 300}[offer]
        p_sellout = _sigmoid((premium_lf - 0.85) * 25)
        return p - fare_delta * p_sellout - 15  # 15 = catering/handling
    return p * {"seat_xl": 0.95, "bag": 0.8, "lounge": 0.55, "fast_track": 0.85}[offer]


def eligible(row) -> list[str]:
    out = []
    lounge_access = row["tier"] in ("silver", "gold") or row["cabin"] in ("J",)
    if not row["has_seat"]:
        out.append("seat_xl")
    if row["cabin"] != "J":
        out.append("bag")
    if not lounge_access:
        out += ["lounge", "fast_track"]
    if row["haul"] == "long" and row["cabin"] == "M":
        out.append("upgrade_W")
    if row["cabin"] in ("M", "W") and not (row["haul"] != "long" and row["cabin"] == "W"):
        out.append("upgrade_J")
    return out


def true_accept_prob(c: pd.DataFrame, offer: str) -> np.ndarray:
    """Hidden ground-truth acceptance model (the thing the ML model must learn)."""
    long = (c.haul == "long").values
    leisure = c.sat_night_stay.values == 1
    spend = np.log1p(c.past_ancillary_spend.values) - 3.5  # centred
    close = (c.days_to_departure.values <= 3).astype(float)
    pr = np.array([price(offer, h) for h in c.haul])
    party = c.party_size.values
    tier = c.tier.astype(str).values
    if offer == "seat_xl":
        z = -2.6 + 0.5 * long + 0.35 * (party == 2) + 0.35 * spend - 0.01 * pr + 0.5 * close + 0.3 * (tier == "none")
    elif offer == "bag":
        z = -3.8 + 2.0 * (c.bags_included.values == 0) + 0.5 * (party >= 3) + 0.4 * leisure + 0.004 * c.lead_days.values - 0.012 * pr
    elif offer == "lounge":
        z = -3.8 + 0.7 * long + 0.6 * (tier == "bronze") + 0.4 * (~leisure) + 0.3 * spend - 0.012 * pr + 0.3 * (party == 2)
    elif offer == "fast_track":
        z = -2.8 + 0.9 * (~leisure) + 0.3 * (~long) + 0.5 * close - 0.05 * pr
    elif offer == "upgrade_W":
        z = -3.8 + 1.0 * (leisure & (party == 2)) + 0.5 * spend + 0.4 * (c.fare_family.astype(str).values != "saver") - 0.003 * pr + 0.6 * close
    else:  # upgrade_J
        z = (-3.2 + 0.8 * (tier == "gold") + 0.5 * (tier == "silver") + 0.6 * spend
             + 0.7 * (leisure & (party <= 2)) - 0.0025 * pr + 0.6 * close)
    z = z + 0.15 * (c.device.values == "ios")
    return _sigmoid(z)


def business_rule(row) -> str:
    """Current production rule: a sensible human-written waterfall."""
    el = eligible(row)
    for o in ["seat_xl", "bag", "upgrade_W", "fast_track", "lounge", "upgrade_J"]:
        if o in el and not (o == "bag" and row["bags_included"]):
            return o
    return el[0]


def generate_customers(n: int, rng) -> pd.DataFrame:
    haul = rng.choice(["short", "long"], n, p=[0.6, 0.4])
    cabin = np.where(rng.random(n) < 0.78, "M", np.where(rng.random(n) < 0.5, "W", "J"))
    cabin = np.where((haul == "short") & (cabin == "W"), "M", cabin)
    fare_family = np.where(cabin == "M", rng.choice(["saver", "standard", "flex"], n, p=[0.55, 0.35, 0.10]),
                           rng.choice(["standard", "flex"], n, p=[0.7, 0.3]))
    tier = rng.choice(["none", "blue", "bronze", "silver", "gold"], n, p=[0.45, 0.3, 0.12, 0.08, 0.05])
    sat = (rng.random(n) < 0.6).astype(int)
    party = np.where(sat == 1, rng.choice([1, 2, 3, 4], n, p=[0.3, 0.45, 0.1, 0.15]), 1)
    return pd.DataFrame({
        "tier": tier, "haul": haul, "cabin": cabin, "fare_family": fare_family,
        "party_size": party, "sat_night_stay": sat,
        "lead_days": rng.integers(3, 180, n),
        "days_to_departure": rng.choice(np.arange(0, 30), n, p=np.r_[np.full(4, 0.06), np.full(26, 0.76 / 26)]),
        "has_seat": (rng.random(n) < np.where(fare_family == "saver", 0.3, 0.75)).astype(int),
        "bags_included": (fare_family != "saver").astype(int),
        "past_ancillary_spend": np.round(rng.gamma(1.2, np.select([tier == t for t in ["none", "blue", "bronze", "silver", "gold"]],
                                                                  [20, 60, 120, 200, 300])), 0),
        "device": rng.choice(["ios", "android"], n, p=[0.6, 0.4]),
        "premium_load_factor": np.round(np.clip(rng.beta(7, 2, n), 0.3, 1.0), 2),
    })


def generate(n_sessions: int = 220_000, seed: int = 11) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    c = generate_customers(n_sessions, rng)
    c = c[eligibility_matrix(c).any(1)].reset_index(drop=True)  # no card shown if nothing is eligible
    n_sessions = len(c)
    c["session_date"] = pd.Timestamp("2025-11-01") + pd.to_timedelta(np.sort(rng.integers(0, 365, n_sessions)), unit="D")

    shown, prop = [], []
    for row in c.to_dict("records"):
        el = eligible(row)
        rule = business_rule(row)
        probs = np.full(len(el), EXPLORE / len(el))
        probs[el.index(rule)] += 1 - EXPLORE
        i = rng.choice(len(el), p=probs)
        shown.append(el[i])
        prop.append(probs[i])
    c["offer"] = shown
    c["propensity"] = prop
    c["price"] = [price(o, h) for o, h in zip(c.offer, c.haul)]
    c["margin"] = [margin(o, h, lf) for o, h, lf in zip(c.offer, c.haul, c.premium_load_factor)]

    p_true = np.zeros(n_sessions)
    for o in OFFERS:
        m = (c.offer == o).values
        if m.any():
            p_true[m] = true_accept_prob(c[m], o)
    c["accepted"] = (rng.random(n_sessions) < p_true).astype(int)
    c["reward"] = c.accepted * c.margin
    return set_categories(c)


def offer_reason(key: str) -> str:
    """Plain-language reason shown on the customer-facing card."""
    if key == "seat_xl":
        return "You haven't picked a seat yet. Stretch out with extra legroom."
    if key == "bag":
        return "Your fare doesn't include a hold bag. It's cheaper to add one now than at the airport."
    if key == "upgrade_W":
        return "More space, better food and priority boarding for the long flight."
    if key == "upgrade_J":
        return "A Business seat is available on your flight at an upgrade price."
    if key == "lounge":
        return "Relax before your flight with lounge access."
    return "Get through security faster on the day."
