"""
Seed the raw data CSVs with an ILLUSTRATIVE historical baseline.

------------------------------------------------------------------------------
!!  IMPORTANT  !!
The numbers produced here are *approximate* reconstructions of Nigeria's macro
history, anchored to broadly-known levels and interpolated between anchors so
that the statistical models have enough history to fit. They are NOT official
statistics and must be replaced/corrected with primary sources before you rely
on any forecast:

  * GDP & CPI ............ National Bureau of Statistics (NBS)
  * MPR / CRR ............ Central Bank of Nigeria (CBN) MPC communiques
  * NTB / OMO stop rates . CBN auction results
  * FGN bond yields ...... DMO auction results / FMDQ

Re-running this script OVERWRITES data/raw/*.csv. Once you start maintaining the
data with real figures, you will not run this again.
------------------------------------------------------------------------------
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

RNG = np.random.default_rng(42)  # deterministic 'texture' so seeds are reproducible


def _interp_monthly(anchors: dict[str, float], start: str, end: str,
                    noise: float = 0.0) -> pd.Series:
    """Linear-interpolate a monthly series between dated anchor points."""
    idx = pd.date_range(start, end, freq="MS")
    a = pd.Series({pd.Timestamp(k): v for k, v in anchors.items()}).sort_index()
    s = a.reindex(a.index.union(idx)).interpolate("time").reindex(idx)
    s = s.ffill().bfill()
    if noise:
        s = s + RNG.normal(0, noise, len(s))
    return s.round(2)


# -----------------------------------------------------------------------------
# Inflation — headline / food / core (% YoY), monthly
# Reflects the 2016-24 climb and the Jan-2025 CPI rebasing step-down.
# -----------------------------------------------------------------------------
def seed_inflation() -> None:
    headline = _interp_monthly({
        "2018-01-01": 15.1, "2018-12-01": 11.4, "2019-12-01": 11.98,
        "2020-06-01": 12.56, "2020-12-01": 15.75, "2021-03-01": 18.17,
        "2021-12-01": 15.63, "2022-06-01": 18.60, "2022-12-01": 21.34,
        "2023-06-01": 22.79, "2023-12-01": 28.92, "2024-06-01": 34.19,
        "2024-12-01": 34.80,
        # NBS rebased the CPI in Jan-2025; headline stepped down on the new base.
        "2025-01-01": 24.48, "2025-04-01": 23.71, "2025-05-01": 22.97,
    }, "2018-01-01", "2025-05-01", noise=0.15)

    food = (headline + _interp_monthly({
        "2018-01-01": 2.0, "2021-03-01": 4.5, "2024-06-01": 6.0,
        "2025-01-01": 2.5, "2025-05-01": 1.5,
    }, "2018-01-01", "2025-05-01")).round(2)

    core = (headline - _interp_monthly({
        "2018-01-01": 3.0, "2021-03-01": 5.0, "2024-06-01": 6.0,
        "2025-01-01": 1.0, "2025-05-01": 1.0,
    }, "2018-01-01", "2025-05-01")).round(2)

    df = pd.DataFrame({"date": headline.index,
                       "headline_yoy": headline.values,
                       "food_yoy": food.values,
                       "core_yoy": core.values})
    df.to_csv(RAW / "inflation.csv", index=False)
    print(f"  inflation.csv      {len(df):>4} rows  {df.date.min().date()} -> {df.date.max().date()}")


# -----------------------------------------------------------------------------
# MPR — actual CBN MPC decisions (event-based, effective dates)
# -----------------------------------------------------------------------------
def seed_mpr() -> None:
    decisions = {
        "2018-01-01": 14.00, "2019-03-26": 13.50, "2020-05-28": 12.50,
        "2020-09-22": 11.50, "2022-05-24": 13.00, "2022-07-19": 14.00,
        "2022-09-27": 15.50, "2022-11-22": 16.50, "2023-01-24": 17.50,
        "2023-03-21": 18.00, "2023-05-24": 18.50, "2023-07-25": 18.75,
        "2024-02-27": 22.75, "2024-03-26": 24.75, "2024-05-21": 26.25,
        "2024-07-23": 26.75, "2024-09-24": 27.25, "2024-11-26": 27.50,
        "2025-05-20": 27.50,
    }
    df = pd.DataFrame({"date": list(decisions.keys()), "mpr": list(decisions.values())})
    df["date"] = pd.to_datetime(df["date"])
    df.to_csv(RAW / "mpr.csv", index=False)
    print(f"  mpr.csv            {len(df):>4} rows  (MPC decision dates)")


def _mpr_monthly() -> pd.Series:
    """Forward-fill the policy rate to a monthly grid (used to seed yields)."""
    mpr = pd.read_csv(RAW / "mpr.csv", parse_dates=["date"]).set_index("date")["mpr"]
    idx = pd.date_range("2018-01-01", "2025-05-01", freq="MS")
    return mpr.reindex(mpr.index.union(idx)).ffill().reindex(idx)


# -----------------------------------------------------------------------------
# Treasury bills (91/182/364d) and OMO — monthly stop rates
# -----------------------------------------------------------------------------
def seed_tbills_omo() -> None:
    # 364-day captures the 2020 yield collapse and the 2024 tightening spike.
    t364 = _interp_monthly({
        "2018-01-01": 15.5, "2019-06-01": 12.5, "2020-01-01": 5.5,
        "2020-07-01": 3.4, "2021-01-01": 1.2, "2021-12-01": 8.2,
        "2022-12-01": 14.7, "2023-06-01": 9.5, "2023-12-01": 12.2,
        "2024-03-01": 21.1, "2024-12-01": 22.9, "2025-05-01": 19.6,
    }, "2018-01-01", "2025-05-01", noise=0.25)
    t182 = (t364 - _interp_monthly({"2018-01-01": 1.5, "2025-05-01": 2.5},
                                    "2018-01-01", "2025-05-01")).round(2)
    t91 = (t364 - _interp_monthly({"2018-01-01": 3.0, "2025-05-01": 4.5},
                                  "2018-01-01", "2025-05-01")).round(2)

    tb = pd.DataFrame({"date": t364.index, "t91": t91.values,
                       "t182": t182.values, "t364": t364.values})
    tb.to_csv(RAW / "tbills.csv", index=False)
    print(f"  tbills.csv         {len(tb):>4} rows")

    omo = (t364 + _interp_monthly({"2018-01-01": 0.3, "2021-01-01": 1.5,
                                   "2025-05-01": 0.5}, "2018-01-01", "2025-05-01")
           + RNG.normal(0, 0.2, len(t364))).round(2)
    od = pd.DataFrame({"date": t364.index, "omo_rate": omo.values})
    od.to_csv(RAW / "omo.csv", index=False)
    print(f"  omo.csv            {len(od):>4} rows")


# -----------------------------------------------------------------------------
# FGN bonds (2/3/5/7/10yr) — monthly secondary-market yields
# -----------------------------------------------------------------------------
def seed_bonds() -> None:
    base = _interp_monthly({
        "2018-01-01": 13.8, "2020-07-01": 8.0, "2021-01-01": 9.5,
        "2022-12-01": 13.8, "2023-12-01": 14.8, "2024-06-01": 19.2,
        "2024-12-01": 20.5, "2025-05-01": 18.6,
    }, "2018-01-01", "2025-05-01", noise=0.2)
    # Upward-sloping term structure off the 2yr anchor.
    spreads = {"y2": 0.0, "y3": 0.5, "y5": 1.2, "y7": 1.6, "y10": 2.0}
    cols = {"date": base.index}
    for tenor, sp in spreads.items():
        cols[tenor] = (base + sp + RNG.normal(0, 0.15, len(base))).round(2).values
    pd.DataFrame(cols).to_csv(RAW / "bonds.csv", index=False)
    print(f"  bonds.csv          {len(base):>4} rows")


# -----------------------------------------------------------------------------
# GDP — real growth (% YoY), quarterly
# -----------------------------------------------------------------------------
def seed_gdp() -> None:
    q = pd.date_range("2018-03-31", "2025-03-31", freq="QE")
    anchors = {
        "2018-03-31": 1.95, "2018-12-31": 2.38, "2019-12-31": 2.55,
        "2020-06-30": -6.10, "2020-09-30": -3.62, "2020-12-31": 0.11,
        "2021-06-30": 5.01, "2021-12-31": 3.98, "2022-06-30": 3.54,
        "2022-12-31": 3.52, "2023-06-30": 2.51, "2023-12-31": 3.46,
        "2024-06-30": 3.19, "2024-12-31": 3.84, "2025-03-31": 3.40,
    }
    a = pd.Series({pd.Timestamp(k): v for k, v in anchors.items()})
    s = a.reindex(a.index.union(q)).interpolate("time").reindex(q).round(2)
    pd.DataFrame({"date": s.index, "gdp_growth_yoy": s.values}).to_csv(
        RAW / "gdp.csv", index=False)
    print(f"  gdp.csv            {len(s):>4} rows  (quarterly)")


# -----------------------------------------------------------------------------
# FX (NGN/USD, effective market rate) and Brent crude (USD/bbl) — monthly
# These are external drivers wired into the VAR and the yield model.
# -----------------------------------------------------------------------------
def seed_fx() -> None:
    ngn = _interp_monthly({
        "2018-01-01": 360, "2019-12-01": 364, "2020-07-01": 460,
        "2021-06-01": 505, "2022-06-01": 610, "2023-05-01": 660,
        # Naira float (Jun-2023) and the Jan/Feb-2024 devaluation.
        "2023-07-01": 770, "2023-12-01": 960, "2024-02-01": 1500,
        "2024-04-01": 1300, "2024-12-01": 1540, "2025-05-01": 1585,
    }, "2018-01-01", "2025-05-01", noise=4.0)
    pd.DataFrame({"date": ngn.index, "ngn_usd": ngn.round(2).values}).to_csv(
        RAW / "fx.csv", index=False)
    print(f"  fx.csv             {len(ngn):>4} rows  (NGN/USD)")


def seed_oil() -> None:
    brent = _interp_monthly({
        "2018-01-01": 69, "2018-12-01": 57, "2019-12-01": 67,
        "2020-04-01": 18, "2020-12-01": 50, "2021-12-01": 75,
        "2022-03-01": 117, "2022-12-01": 81, "2023-12-01": 78,
        "2024-06-01": 83, "2024-12-01": 74, "2025-05-01": 65,
    }, "2018-01-01", "2025-05-01", noise=1.0)
    pd.DataFrame({"date": brent.index, "brent_usd": brent.round(2).values}).to_csv(
        RAW / "oil.csv", index=False)
    print(f"  oil.csv            {len(brent):>4} rows  (Brent USD/bbl)")


def main() -> None:
    print("Seeding ILLUSTRATIVE raw data into", RAW)
    seed_inflation()
    seed_mpr()
    seed_tbills_omo()
    seed_bonds()
    seed_gdp()
    seed_fx()
    seed_oil()
    print("Done. Replace these with official NBS / CBN / DMO / market figures before use.")


if __name__ == "__main__":
    main()
