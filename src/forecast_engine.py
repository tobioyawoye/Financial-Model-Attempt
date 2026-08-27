"""
Orchestrate the indicator models into one coherent forecast bundle.

Flow:
    inflation (SARIMA) ┐
    gdp (ARIMA)        ├─> MPR (Taylor rule) ─> yields (regression on MPR+infl)
                       VAR(inflation, MPR, 1Y bill)  [independent cross-check]
"""
from __future__ import annotations

from dataclasses import dataclass, field
import pandas as pd

from .config import Config, load_config
from .data_loader import MacroData, load_macro_data
from .models import (InflationModel, GdpModel, MprTaylorModel,
                     YieldCurveModel, VarCrossCheck)
from .models.base import Forecast


@dataclass
class ForecastBundle:
    inflation: Forecast
    gdp: Forecast
    mpr: Forecast
    yields: dict[str, Forecast]
    var: dict[str, Forecast]
    data: MacroData
    meta: dict = field(default_factory=dict)

    def all_indicator_frames(self) -> dict[str, pd.DataFrame]:
        """Flatten to {name: frame} for export."""
        flat = {"inflation_headline_yoy": self.inflation.frame,
                "gdp_growth_yoy": self.gdp.frame,
                "mpr": self.mpr.frame}
        flat.update({t: f.frame for t, f in self.yields.items()})
        return flat


def _yoy_from_mom(hist_level: pd.Series, mom_forecast: pd.Series) -> pd.Series:
    """Compound a MoM-% forecast onto the last level, then return YoY % so the
    yield regression (fitted on historical YoY) gets a consistent driver path."""
    cur = float(hist_level.iloc[-1])
    fc_levels = {}
    for dt, m in mom_forecast.items():
        cur *= (1 + float(m) / 100.0)
        fc_levels[dt] = cur
    full = pd.concat([hist_level, pd.Series(fc_levels)])
    yoy = full.pct_change(12) * 100
    return yoy.reindex(mom_forecast.index)


def run_forecast(cfg: Config | None = None) -> ForecastBundle:
    cfg = cfg or load_config()
    data = load_macro_data(cfg)
    h = cfg["horizon"]["months"]
    hq = cfg["horizon"]["quarters"]

    infl = InflationModel(cfg).fit_forecast(data.monthly, h)
    gdp = GdpModel(cfg).fit_forecast(data.gdp, hq)

    current_mpr = float(data.mpr_events["mpr"].iloc[-1])
    mpr = MprTaylorModel(cfg).fit_forecast(current_mpr, infl.frame, gdp.frame, h)

    # VAR runs before yields: besides being a cross-check, it supplies the
    # forecast external-driver paths (naira/oil YoY) the yield model needs.
    var = VarCrossCheck(cfg).fit_forecast(data.monthly, h)

    future_drivers = pd.DataFrame(index=infl.frame.index)
    future_drivers["mpr"] = mpr.frame["mean"].reindex(future_drivers.index).ffill()
    future_drivers["headline_yoy"] = infl.frame["mean"]
    # Reconstruct YoY external-driver paths from the VAR's MoM forecasts.
    for mom_name, level_name, yoy_name in cfg["var"].get("reconstruct_yoy", []):
        if mom_name in var and not var[mom_name].frame.empty:
            yoy = _yoy_from_mom(data.monthly[level_name].dropna(),
                                var[mom_name].frame["mean"])
            future_drivers[yoy_name] = yoy.reindex(future_drivers.index)

    yields = YieldCurveModel(cfg).fit_forecast(data.monthly, future_drivers, h)

    meta = {
        "horizon_months": h,
        "horizon_quarters": hq,
        "current_mpr": current_mpr,
        "last_observations": data.last_obs,
    }
    return ForecastBundle(infl, gdp, mpr, yields, var, data, meta)
