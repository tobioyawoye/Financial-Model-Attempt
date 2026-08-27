# Raw data — sources & update procedure

> ⚠️ The CSVs in this folder were **seeded with illustrative, approximate
> figures** (`scripts/seed_data.py`) so the models can fit out of the box.
> **Replace them with official data before relying on any forecast.**

This is the only place you edit when new macro data is released. Keep each file
in its existing schema (don't rename columns) and keep dates ascending.

| File | Frequency | Columns | Official source |
|------|-----------|---------|-----------------|
| `inflation.csv` | Monthly (`YYYY-MM-01`) | `headline_yoy, food_yoy, core_yoy` | **NBS** CPI report |
| `gdp.csv` | Quarterly (quarter-end) | `gdp_growth_yoy` (real, % YoY) | **NBS** GDP report |
| `mpr.csv` | Per MPC decision (effective date) | `mpr` | **CBN** MPC communique |
| `tbills.csv` | Monthly | `t91, t182, t364` (stop/secondary %) | **CBN** NTB auction results |
| `omo.csv` | Monthly | `omo_rate` | **CBN** OMO auction results |
| `bonds.csv` | Monthly | `y2, y3, y5, y7, y10` (%) | **DMO** / FMDQ |
| `fx.csv` | Monthly | `ngn_usd` (NGN/USD) | **auto-fetched** (Yahoo) — see below |
| `oil.csv` | Monthly | `brent_usd` (USD/bbl) | **auto-fetched** (FRED/Yahoo) — see below |

`fx.csv` and `oil.csv` are the external drivers wired into the VAR and the yield
model. They can be refreshed automatically:

```
python scripts/update_data.py
```

This pulls the latest FX and Brent (monthly averages) and merges them in. It
needs network access to the data hosts — open on GitHub Actions runners, but in
Claude Code on the web you must add them to your environment's egress allowlist
(`fred.stlouisfed.org`, `query1.finance.yahoo.com`). The NBS/CBN/DMO series above
have no clean public API and stay manual.

## How to update when a report drops

1. Append the new row(s) to the relevant CSV (e.g. new CPI print → add a row to
   `inflation.csv`; new MPC decision → add a row to `mpr.csv`).
2. Run the update workflow:
   ```
   python scripts/run_update.py
   ```
3. Review the brief, record your assessment in `overrides.yaml`, approve.

## Frequencies & alignment

`src/data_loader.py` forward-fills the event-based MPR onto a monthly grid and
aligns everything to the inflation calendar for the multivariate models. You
don't need to pre-align anything — just append clean rows.
