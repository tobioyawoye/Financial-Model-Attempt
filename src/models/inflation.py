"""Headline CPI inflation (% YoY) — seasonal ARIMA (SARIMA)."""
from __future__ import annotations

import warnings
import pandas as pd
from statsmodels.tsa.statespace.sarimax import SARIMAX

from .base import Forecast, empty_forecast


class InflationModel:
    def __init__(self, cfg):
        self.col = cfg["inflation"]["target_series"]
        self.order = tuple(cfg["inflation"]["sarima"]["order"])
        self.seasonal_order = tuple(cfg["inflation"]["sarima"]["seasonal_order"])

    def fit_forecast(self, monthly: pd.DataFrame, horizon: int) -> Forecast:
        y = monthly[self.col].dropna().asfreq("MS")
        if len(y) < 24:
            return empty_forecast("inflation", "need >= 24 monthly observations")

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = SARIMAX(y, order=self.order, seasonal_order=self.seasonal_order,
                          enforce_stationarity=False,
                          enforce_invertibility=False).fit(disp=False)
            fc = res.get_forecast(steps=horizon)

        mean = fc.predicted_mean
        ci = fc.conf_int(alpha=0.20)   # 80% interval
        frame = pd.DataFrame({
            "mean": mean,
            "lower": ci.iloc[:, 0].values,
            "upper": ci.iloc[:, 1].values,
        })
        frame.index.name = "date"
        return Forecast(
            "inflation_headline_yoy", frame,
            method=f"SARIMA{self.order}x{self.seasonal_order}",
            drivers={"last_actual": round(float(y.iloc[-1]), 2),
                     "aic": round(float(res.aic), 1)},
            notes="Seasonal ARIMA on headline CPI YoY. Watch for base effects / "
                  "CPI rebasing breaks, which the model treats as level shifts.",
        ).round()
