"""
Monetary Policy Rate (MPR) — Taylor-rule implied path.

    MPR*_t = r_star + infl_t + a*(infl_t - target) + b*(output_gap_t)

This is a *model-implied* policy path driven by the inflation forecast and the
output gap. The MPC sets the rate discretely and judgementally, so:
  * the implied target is rounded to a realistic step grid (e.g. 25bps), and
  * the path is smoothed with a per-meeting move cap (partial adjustment).
The analyst is expected to override this path during review with their read of
the MPC's reaction function.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .base import Forecast


class MprTaylorModel:
    def __init__(self, cfg):
        t = cfg["mpr"]["taylor"]
        self.r_star = t["r_star"]
        self.a = t["inflation_weight"]
        self.b = t["output_gap_weight"]
        self.target = cfg["inflation"]["cbn_target"]
        self.potential = cfg["gdp"]["potential_growth"]
        self.step = cfg["mpr"]["step_bps"] / 100.0
        self.max_move = cfg["mpr"]["max_move_per_meeting_bps"] / 100.0

    def _round_step(self, x: float) -> float:
        return round(x / self.step) * self.step

    def fit_forecast(self, current_mpr: float, infl_fc: pd.DataFrame,
                     gdp_fc: pd.DataFrame, horizon: int) -> Forecast:
        infl_path = infl_fc["mean"].reindex(
            pd.date_range(infl_fc.index.min(), periods=horizon, freq="MS")).ffill()

        # Output gap (monthly): forward-fill the quarterly GDP forecast gap.
        if not gdp_fc.empty:
            gap_q = gdp_fc["mean"] - self.potential
            gap_m = gap_q.reindex(infl_path.index, method="ffill").bfill().fillna(0.0)
        else:
            gap_m = pd.Series(0.0, index=infl_path.index)

        implied = self.r_star + infl_path + self.a * (infl_path - self.target) \
            + self.b * gap_m

        # Partial adjustment with a per-step move cap, starting from current MPR.
        path, rate = [], float(current_mpr)
        for tgt in implied:
            step_target = self._round_step(tgt)
            move = float(np.clip(step_target - rate, -self.max_move, self.max_move))
            rate = self._round_step(rate + move)
            path.append(rate)

        mean = pd.Series(path, index=infl_path.index)
        band = np.linspace(0.5, 2.0, len(mean))  # widening uncertainty (±, %)
        frame = pd.DataFrame({"mean": mean.values,
                              "lower": mean.values - band,
                              "upper": mean.values + band}, index=mean.index)
        frame.index.name = "date"
        return Forecast(
            "mpr", frame, method="Taylor rule (partial-adjustment, step-rounded)",
            drivers={"current_mpr": current_mpr,
                     "implied_terminal": round(float(self._round_step(implied.iloc[-1])), 2),
                     "neutral_real_rate": self.r_star},
            notes="Model-implied path only. The MPC is judgemental — override the "
                  "path with your view of the reaction function during review.",
        ).round()
