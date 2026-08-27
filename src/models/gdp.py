"""Real GDP growth (% YoY) — quarterly ARIMA."""
from __future__ import annotations

import warnings
import pandas as pd
from statsmodels.tsa.arima.model import ARIMA

from .base import Forecast, empty_forecast


class GdpModel:
    def __init__(self, cfg):
        self.col = cfg["gdp"]["target_series"]
        self.order = tuple(cfg["gdp"]["arima"]["order"])

    def fit_forecast(self, gdp: pd.DataFrame, horizon_q: int) -> Forecast:
        y = gdp[self.col].dropna().asfreq("QE")
        if len(y) < 12:
            return empty_forecast("gdp", "need >= 12 quarterly observations")

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = ARIMA(y, order=self.order).fit()
            fc = res.get_forecast(steps=horizon_q)

        mean = fc.predicted_mean
        ci = fc.conf_int(alpha=0.20)
        frame = pd.DataFrame({
            "mean": mean,
            "lower": ci.iloc[:, 0].values,
            "upper": ci.iloc[:, 1].values,
        })
        frame.index.name = "date"
        return Forecast(
            "gdp_growth_yoy", frame,
            method=f"ARIMA{self.order}",
            drivers={"last_actual": round(float(y.iloc[-1]), 2),
                     "aic": round(float(res.aic), 1)},
            notes="Quarterly real GDP growth. Oil output and FX/fuel-subsidy "
                  "shocks are not modelled explicitly — adjust during review.",
        ).round()
