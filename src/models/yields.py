"""
Fixed-income yields — driven off the policy rate and inflation.

For each instrument/tenor we fit, on history:

    yield_tenor = c + b1*MPR + b2*inflation + b3*fx_yoy + b4*brent_yoy   (OLS)

then project it using the forecast paths of those drivers (MPR from the Taylor
model, inflation from SARIMA, and naira/oil YoY from the VAR). Drivers without a
forecast path at run time are dropped from both fit and projection, so the model
degrades gracefully. Tenors with too little history (or a poor fit) fall back to
a term-premium spread over the forecast 364-day bill, keeping the whole curve
internally consistent with the policy, inflation and external-driver views.
"""
from __future__ import annotations

import warnings
import numpy as np
import pandas as pd
import statsmodels.api as sm

from .base import Forecast


class YieldCurveModel:
    MIN_OBS = 18
    MIN_R2 = 0.25

    def __init__(self, cfg):
        ins = cfg["yields"]["instruments"]
        self.tenors = ins["tbills"] + ins["omo"] + ins["bonds"]
        self.configured_drivers = cfg["yields"]["regression"]["drivers"]
        self.fallback_tp = {k: v / 100.0
                            for k, v in cfg["yields"]["fallback_term_premium_bps"].items()}

    def _resolve_drivers(self, monthly, future_drivers):
        """Use only drivers we have BOTH history and a forecast path for."""
        return [d for d in self.configured_drivers
                if d in monthly.columns and d in future_drivers.columns]

    def _fit_one(self, monthly, tenor, future_drivers, drivers):
        """Return (Forecast, ok) — ok False means fall back to term premium."""
        cols = [tenor] + drivers
        d = monthly[cols].dropna()
        if len(d) < self.MIN_OBS:
            return None, False
        X = sm.add_constant(d[drivers])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = sm.OLS(d[tenor], X).fit()
        if res.rsquared < self.MIN_R2:
            return res, False

        Xf = sm.add_constant(future_drivers[drivers], has_constant="add")
        pred = res.get_prediction(Xf)
        mean = pred.predicted_mean
        ci = pred.conf_int(alpha=0.20)
        frame = pd.DataFrame({"mean": mean, "lower": ci[:, 0], "upper": ci[:, 1]},
                             index=future_drivers.index)
        frame.index.name = "date"
        betas = {f"beta_{d}": round(float(res.params.get(d, np.nan)), 2)
                 for d in drivers}
        f = Forecast(
            tenor, frame, method=f"OLS({', '.join(drivers)})",
            drivers={"r2": round(float(res.rsquared), 2), **betas},
        ).round()
        return f, True

    def fit_forecast(self, monthly, future_drivers, horizon) -> dict[str, Forecast]:
        drivers = self._resolve_drivers(monthly, future_drivers)
        idx = future_drivers.index

        # Anchor tenor (364-day bill) used for term-premium fallbacks.
        anchor_fc, anchor_ok = self._fit_one(monthly, "t364", future_drivers, drivers)
        if not anchor_ok or anchor_fc is None:
            base = float(monthly["t364"].dropna().iloc[-1]) if "t364" in monthly else 15.0
            anchor_mean = pd.Series(base, index=idx)
        else:
            anchor_mean = anchor_fc.frame["mean"]

        out: dict[str, Forecast] = {}
        for tenor in self.tenors:
            if tenor not in monthly.columns:
                continue
            f, ok = self._fit_one(monthly, tenor, future_drivers, drivers)
            if ok and f is not None:
                out[tenor] = f
                continue
            # Fallback: spread over the anchor 364-day forecast.
            tp = self.fallback_tp.get(tenor, 0.0)
            mean = anchor_mean + tp
            band = np.linspace(0.75, 2.5, len(mean))
            frame = pd.DataFrame({"mean": mean.values,
                                  "lower": mean.values - band,
                                  "upper": mean.values + band}, index=mean.index)
            frame.index.name = "date"
            out[tenor] = Forecast(
                tenor, frame, method="term-premium over 364d bill",
                drivers={"term_premium_bps": int(tp * 100)},
                notes="Insufficient history / weak fit — projected as a fixed "
                      "spread over the 1-year bill. Override the spread if needed.",
            ).round()
        return out
