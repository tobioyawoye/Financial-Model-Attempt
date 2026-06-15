"""
Load the raw macro CSVs into tidy, frequency-aligned pandas objects.

The engine works with two frequencies:
  * monthly  — inflation, MPR (forward-filled from decision dates), yields
  * quarterly — GDP

`MacroData.monthly` is the single aligned monthly frame the multivariate models
(VAR, yield regression) consume.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import pandas as pd

from .config import Config


def _read(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(
            f"Missing data file: {path}. Run `python scripts/seed_data.py` "
            "or add the official CSV before forecasting.")
    df = pd.read_csv(path, parse_dates=["date"]).sort_values("date")
    return df.set_index("date")


@dataclass
class MacroData:
    inflation: pd.DataFrame   # monthly: headline_yoy, food_yoy, core_yoy
    gdp: pd.DataFrame         # quarterly: gdp_growth_yoy
    mpr_events: pd.DataFrame  # event-based: mpr
    tbills: pd.DataFrame      # monthly: t91, t182, t364
    omo: pd.DataFrame         # monthly: omo_rate
    bonds: pd.DataFrame       # monthly: y2..y10
    fx: pd.DataFrame          # monthly: ngn_usd
    oil: pd.DataFrame         # monthly: brent_usd
    monthly: pd.DataFrame     # everything above aligned to month-start

    @property
    def last_obs(self) -> dict[str, str]:
        """Latest observation date per source — shown in the review brief."""
        return {
            "inflation": str(self.inflation.index.max().date()),
            "gdp": str(self.gdp.index.max().date()),
            "mpr": str(self.mpr_events.index.max().date()),
            "tbills": str(self.tbills.index.max().date()),
            "bonds": str(self.bonds.index.max().date()),
            "fx": str(self.fx.index.max().date()),
            "oil": str(self.oil.index.max().date()),
        }


def load_macro_data(cfg: Config) -> MacroData:
    raw = cfg.path("raw_data")

    inflation = _read(raw / "inflation.csv")
    gdp = _read(raw / "gdp.csv")
    mpr_events = _read(raw / "mpr.csv")
    tbills = _read(raw / "tbills.csv")
    omo = _read(raw / "omo.csv")
    bonds = _read(raw / "bonds.csv")
    fx = _read(raw / "fx.csv")
    oil = _read(raw / "oil.csv")

    # Build the aligned monthly frame on the inflation calendar.
    idx = pd.date_range(inflation.index.min(), inflation.index.max(), freq="MS")
    monthly = pd.DataFrame(index=idx)
    monthly = monthly.join(inflation)
    monthly = monthly.join(tbills).join(omo).join(bonds)
    monthly = monthly.join(fx).join(oil)

    # MPR is event-based -> forward-fill onto the monthly grid.
    mpr_m = mpr_events["mpr"].reindex(
        mpr_events.index.union(idx)).ffill().reindex(idx)
    monthly["mpr"] = mpr_m

    monthly = monthly.ffill()
    # External-driver transforms:
    #   *_mom (month-on-month %) — stationary, fed to the VAR for stability;
    #   *_yoy (year-on-year %)   — the yield regression's driver, reconstructed
    #                              from the VAR's MoM forecast at run time.
    monthly["fx_mom"] = monthly["ngn_usd"].pct_change(1) * 100
    monthly["brent_mom"] = monthly["brent_usd"].pct_change(1) * 100
    monthly["fx_yoy"] = monthly["ngn_usd"].pct_change(12) * 100
    monthly["brent_yoy"] = monthly["brent_usd"].pct_change(12) * 100
    monthly = monthly.dropna(how="all")
    return MacroData(inflation, gdp, mpr_events, tbills, omo, bonds, fx, oil, monthly)
