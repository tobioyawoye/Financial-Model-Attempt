# Nigeria Macro Forecast Model

A forecasting/projection model for the key Nigerian macro and rates variables —
**GDP growth, inflation, the Monetary Policy Rate (MPR), and fixed-income yields
(Treasury bills, OMO, FGN bonds)** — with a built-in **human-in-the-loop gate**:
the model drafts an updated projection whenever new data/news lands, but
**nothing is published until you record your assessment and sign off.**

It is an **Excel + Python hybrid**: Python ingests the data and runs the
statistical engine; the deliverable is a formatted Excel workbook (dashboard +
per-indicator tabs) plus tidy CSVs.

---

## The workflow (this is the core idea)

```
   you update data/raw/*.csv            ┌─────────────────────────────┐
   when a report/news drops             │  STEP 1  run_update.py      │
            │                           │  fit models → DRAFT a       │
            ▼                           │  PENDING run (publishes     │
   python scripts/run_update.py ───────▶│  nothing)                   │
                                        └──────────────┬──────────────┘
                                                       │ writes
                                        review_brief.md + overrides.yaml + DRAFT.xlsx
                                                       │
                       you read the brief, write your  │
                       assessment & any overrides,      ▼
                       set approved: true        ┌─────────────────────────────┐
            │                                    │  STEP 2  approve.py <run_id> │
            └───────────────────────────────────▶│  GATE: refuses unless you   │
                                                 │  assessed + approved, then  │
                                                 │  publishes the official     │
                                                 │  workbook + CSVs            │
                                                 └─────────────────────────────┘
```

The gate (enforced in `src/overrides.py::validate_gate`, configurable under
`review:` in `config/settings.yaml`) blocks publishing unless you have:

1. written a non-trivial `analyst_assessment` (your opinion), **and**
2. set `approved: true` with your `analyst_name`.

So the model can refresh itself on every new release, but **your judgement is
always the last step before anything is concluded.**

---

## Quick start

```bash
pip install -r requirements.txt

# (first time only) seed illustrative history so the models can fit
python scripts/seed_data.py

# STEP 1 — draft a forecast update
python scripts/run_update.py
#   -> creates forecasts/pending/<run_id>/ with:
#        review_brief.md     (read this)
#        overrides.yaml       (your input file)
#        DRAFT_<run_id>.xlsx  (draft workbook)

# ...edit forecasts/pending/<run_id>/overrides.yaml:
#     analyst_assessment: "..."   # required
#     analyst_name: "..."         # required
#     approved: true              # required
#     overrides: { mpr: {"2025-07-01": 27.50}, ... }   # optional

# STEP 2 — publish (only succeeds once the gate is satisfied)
python scripts/approve.py <run_id>
#   -> forecasts/approved/<run_id>/Nigeria_Macro_Model_<run_id>.xlsx
#   -> forecasts/approved/latest/Nigeria_Macro_Model_latest.xlsx
#   -> forecasts/approved/CHANGELOG.md  (your sign-off, audit trail)
```

> **First, replace the seed data with official figures.** See
> [`data/raw/README.md`](data/raw/README.md) — sources are NBS (GDP, CPI), CBN
> (MPR, NTB, OMO) and DMO/FMDQ (bonds).

---

## The forecasting engine (advanced statistical)

| Indicator | Model | Notes |
|-----------|-------|-------|
| **Inflation** (headline % YoY) | Seasonal ARIMA (SARIMA) | monthly; handles seasonality & base effects |
| **GDP** (real % YoY) | ARIMA | quarterly |
| **MPR** | **Taylor rule** with partial adjustment | `r* + π + a(π−π*) + b·gap`, step-rounded, move-capped — model-*implied*, meant to be overridden |
| **T-bills / OMO / bonds** | **OLS regression on MPR + inflation**, per tenor | yields stay consistent with the policy & inflation view; thin tenors fall back to a term-premium spread over the 1-year bill |
| **Cross-check** | **VAR**(inflation, MPR, 364d bill) | independent second opinion; large gaps are flagged in the brief |

The chain is coherent: inflation & GDP → MPR (Taylor) → yields (regression on
MPR + inflation), with the VAR as a separate sanity check.

Everything that drives the engine — model orders, the Taylor weights, the CBN
inflation target, term premia, horizon, and the review-gate rules — lives in
[`config/settings.yaml`](config/settings.yaml), not in code.

---

## How overrides blend in

In `overrides.yaml` you map dates to your values, e.g.:

```yaml
overrides:
  mpr: {"2025-07-01": 27.50, "2025-12-01": 27.50, "2026-06-01": 27.00}
  inflation_headline_yoy: {"2025-12-01": 20.0}
```

- Dates you specify **replace** the model mean exactly.
- Dates **between** two of your overrides are linearly interpolated.
- Dates **outside** your range keep the model path, shifted to join your nearest
  override without a jump.
- Confidence bands are preserved around your adjusted path.

The published workbook shows **model vs. FINAL (approved)** side by side, so the
effect of your judgement is transparent and auditable.

---

## Project layout

```
config/settings.yaml      all assumptions & gate rules (edit here, not code)
data/raw/*.csv            the only files you maintain as data is released
scripts/
  seed_data.py            one-off: illustrative history
  run_update.py           STEP 1 — draft a pending forecast
  approve.py              STEP 2 — gated publish
src/
  data_loader.py          load & align the CSVs
  forecast_engine.py      orchestrates the models
  models/                 inflation, gdp, mpr, yields, var
  overrides.py            the human-in-the-loop gate + override blending
  review_brief.py         the markdown brief you read
  excel_export.py         the Excel deliverable
  store.py                CSV (de)serialisation so you publish what you reviewed
forecasts/
  pending/<run_id>/       drafts awaiting your sign-off
  approved/<run_id>/      published forecasts + CHANGELOG audit trail
tests/                    pytest suite
```

Run the tests with `python -m pytest`.

---

## Roadmap / where to extend

- **Automation**: today you trigger `run_update.py` manually (by design — full
  control). It can later be wired to a scheduled Claude Code on the web trigger
  or cron that drafts a pending run automatically and pings you to review — the
  human gate stays exactly as is.
- **Richer drivers**: add FX (NGN/USD), Brent crude and money-supply series to
  the VAR / yield regression for stronger structural linkages.
- **Scenarios**: add explicit hawkish/dovish or oil-shock scenario columns.

> ⚠️ **Disclaimer:** seeded figures are illustrative. This is a modelling
> framework, not investment advice. Always validate against primary sources and
> apply your own judgement — which is exactly what the approval gate is for.
