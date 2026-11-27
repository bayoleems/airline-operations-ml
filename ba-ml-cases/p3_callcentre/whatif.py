"""What-if: forecast calls and agents for the next hours if Ops Control cancels flights now."""
from __future__ import annotations

import numpy as np
import pandas as pd

from p3_callcentre.model import agents_required, predict


def _rebuild(win: pd.DataFrame) -> pd.DataFrame:
    cp = win.cancel_pax
    win["cancel_pax_0_6"] = cp.rolling(6, min_periods=1).sum()
    win["cancel_pax_6_24"] = cp.shift(6).rolling(18, min_periods=1).sum().fillna(0)
    win["cancel_pax_24_48"] = cp.shift(24).rolling(24, min_periods=1).sum().fillna(0)
    win["cancel_pax_next_12"] = cp[::-1].rolling(12, min_periods=1).sum()[::-1].shift(-1).fillna(0)
    return win


def scenario(series, models, t0, extra_pax, spread, horizon=48, aht_mult=1.5):
    win = series[(series.ts >= t0 - pd.Timedelta(hours=60)) & (series.ts < t0 + pd.Timedelta(hours=horizon + 12))].copy().reset_index(drop=True)
    i0 = int(win.index[win.ts == t0][0])
    base = _rebuild(win.copy())
    scen = win.copy()
    scen.loc[i0: i0 + spread - 1, "cancel_pax"] += extra_pax / spread
    scen = _rebuild(scen)
    out = base.loc[i0: i0 + horizon - 1, ["ts"]].copy()
    pb = predict(models, base.loc[i0: i0 + horizon - 1])
    ps = predict(models, scen.loc[i0: i0 + horizon - 1])
    out["calls_normal"], out["calls_scenario"], out["p90_scenario"] = pb.model.values, ps.model.values, ps.p90.values
    hrs = np.arange(horizon)
    aht_normal = np.full(horizon, 7.5)
    aht_scen = np.where(hrs < 36, 7.5 * aht_mult, 7.5)
    out["agents_normal"] = agents_required(pb.p90.values, aht_normal)
    out["agents_scenario"] = agents_required(ps.p90.values, aht_scen)
    out["extra_agents"] = np.maximum(out.agents_scenario - out.agents_normal, 0)
    return out
