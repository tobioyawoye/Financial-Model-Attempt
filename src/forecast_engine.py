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


def run_forecast(cfg: Config | None = None) -> ForecastBundle:
    cfg = cfg or load_config()
    data = load_macro_data(cfg)
    h = cfg["horizon"]["months"]
    hq = cfg["horizon"]["quarters"]

    infl = InflationModel(cfg).fit_forecast(data.monthly, h)
    gdp = GdpModel(cfg).fit_forecast(data.gdp, hq)

    current_mpr = float(data.mpr_events["mpr"].iloc[-1])
    mpr = MprTaylorModel(cfg).fit_forecast(current_mpr, infl.frame, gdp.frame, h)

    yields = YieldCurveModel(cfg).fit_forecast(data.monthly, mpr.frame, infl.frame, h)
    var = VarCrossCheck(cfg).fit_forecast(data.monthly, h)

    meta = {
        "horizon_months": h,
        "horizon_quarters": hq,
        "current_mpr": current_mpr,
        "last_observations": data.last_obs,
    }
    return ForecastBundle(infl, gdp, mpr, yields, var, data, meta)
