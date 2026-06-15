"""
VAR cross-check — joint monthly dynamics of inflation, policy rate and the
364-day bill. This is an INDEPENDENT second opinion on the inflation->policy->
yields chain, not the headline forecast. Large gaps between the VAR and the
structural models are exactly what the analyst should scrutinise during review.
"""
from __future__ import annotations

import warnings
import numpy as np
import pandas as pd
from statsmodels.tsa.api import VAR

from .base import Forecast, empty_forecast


class VarCrossCheck:
    def __init__(self, cfg):
        self.vars = cfg["var"]["variables"]
        self.max_lags = cfg["var"]["max_lags"]

    def fit_forecast(self, monthly: pd.DataFrame, horizon: int) -> dict[str, Forecast]:
        data = monthly[self.vars].dropna()
        if len(data) < self.max_lags + 24:
            return {v: empty_forecast(f"var_{v}", "insufficient history for VAR")
                    for v in self.vars}

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model = VAR(data)
            lag = max(1, model.select_order(self.max_lags).aic or 1)
            res = model.fit(lag)
            # Stability guard: an explosive VAR yields meaningless paths. Step the
            # lag down until the companion matrix is stable (or we hit lag 1).
            while lag > 1 and not res.is_stable(verbose=False):
                lag -= 1
                res = model.fit(lag)
            mid, lo, hi = res.forecast_interval(
                data.values[-lag:], steps=horizon, alpha=0.20)

        idx = pd.date_range(data.index.max() + pd.offsets.MonthBegin(1),
                            periods=horizon, freq="MS")
        out: dict[str, Forecast] = {}
        for i, v in enumerate(self.vars):
            frame = pd.DataFrame({"mean": mid[:, i], "lower": lo[:, i],
                                  "upper": hi[:, i]}, index=idx)
            frame.index.name = "date"
            out[v] = Forecast(f"var_{v}", frame, method=f"VAR(p={lag})",
                              drivers={"lag_order": int(lag)}).round()
        return out
