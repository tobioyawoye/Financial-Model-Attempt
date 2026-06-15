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
