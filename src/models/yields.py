"""
Fixed-income yields — driven off the policy rate and inflation.

For each instrument/tenor we fit, on history:

    yield_tenor = c + b1 * MPR + b2 * headline_inflation   (OLS)

then project it using the forecast MPR path and inflation path. Tenors with too
little history (or a poor fit) fall back to a term-premium spread over the
forecast 364-day bill. This keeps the whole curve internally consistent with the
policy and inflation views.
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
        self.drivers = cfg["yields"]["regression"]["drivers"]
        self.fallback_tp = {k: v / 100.0
                            for k, v in cfg["yields"]["fallback_term_premium_bps"].items()}

    def _future_x(self, mpr_fc, infl_fc, horizon):
        idx = pd.date_range(infl_fc.index.min(), periods=horizon, freq="MS")
        x = pd.DataFrame(index=idx)
        x["mpr"] = mpr_fc["mean"].reindex(idx).ffill()
        x["headline_yoy"] = infl_fc["mean"].reindex(idx).ffill()
        return x

    def _fit_one(self, monthly, tenor, fx):
        """Return (Forecast, ok) — ok False means fall back to term premium."""
        cols = [tenor] + self.drivers
        d = monthly[cols].dropna()
        if len(d) < self.MIN_OBS:
            return None, False
        X = sm.add_constant(d[self.drivers])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = sm.OLS(d[tenor], X).fit()
        if res.rsquared < self.MIN_R2:
            return res, False

        Xf = sm.add_constant(fx[self.drivers], has_constant="add")
        pred = res.get_prediction(Xf)
        mean = pred.predicted_mean
        ci = pred.conf_int(alpha=0.20)
        frame = pd.DataFrame({"mean": mean, "lower": ci[:, 0], "upper": ci[:, 1]},
                             index=fx.index)
        frame.index.name = "date"
        f = Forecast(
            tenor, frame, method="OLS(MPR, inflation)",
            drivers={"r2": round(float(res.rsquared), 2),
                     "beta_mpr": round(float(res.params.get("mpr", np.nan)), 2),
                     "beta_infl": round(float(res.params.get("headline_yoy", np.nan)), 2)},
        ).round()
        return f, True

    def fit_forecast(self, monthly, mpr_fc, infl_fc, horizon) -> dict[str, Forecast]:
        fx = self._future_x(mpr_fc, infl_fc, horizon)

        # Anchor tenor (364-day bill) used for term-premium fallbacks.
        anchor_fc, anchor_ok = self._fit_one(monthly, "t364", fx)
        if not anchor_ok or anchor_fc is None:
            base = float(monthly["t364"].dropna().iloc[-1]) if "t364" in monthly else 15.0
            anchor_mean = pd.Series(base, index=fx.index)
        else:
            anchor_mean = anchor_fc.frame["mean"]

        out: dict[str, Forecast] = {}
        for tenor in self.tenors:
            if tenor not in monthly.columns:
                continue
            f, ok = self._fit_one(monthly, tenor, fx)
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
