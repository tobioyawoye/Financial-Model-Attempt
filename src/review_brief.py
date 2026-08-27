"""Generate the human-readable review brief for a pending run — the document
the analyst reads before recording an assessment and approving."""
from __future__ import annotations

import pandas as pd

from .forecast_engine import ForecastBundle


def _fmt_path(frame: pd.DataFrame, steps=(0, 2, 5, 11)) -> str:
    bits = []
    for s in steps:
        if s < len(frame):
            dt = pd.Timestamp(frame.index[s]).strftime("%b-%y")
            bits.append(f"{dt}: {frame['mean'].iloc[s]:.2f}")
    return " | ".join(bits)


def _gap_flag(model_frame, var_frame) -> str:
    if model_frame.empty or var_frame.empty:
        return ""
    n = min(len(model_frame), len(var_frame))
    diff = (model_frame["mean"].iloc[:n].values - var_frame["mean"].iloc[:n].values)
    md = float(pd.Series(diff).abs().mean())
    if md > 2.0:
        return f"  ⚠️  diverges from VAR by ~{md:.1f}pp on average — investigate."
    return f"  (consistent with VAR, ~{md:.1f}pp avg gap)"


def build_brief(bundle: ForecastBundle, run_id: str) -> str:
    m = bundle.meta
    lo = m["last_observations"]
    L = []
    L.append(f"# Macro forecast review brief — run `{run_id}`\n")
    L.append("> **Action required:** read this, then record your assessment and "
             "set `approved: true` in `overrides.yaml`. Nothing is published "
             "until you sign off.\n")
    L.append("## Data vintage")
    for k, v in lo.items():
        L.append(f"- **{k}**: last obs {v}")
    L.append(f"\n## Forecast horizon\n{m['horizon_months']} months "
             f"/ {m['horizon_quarters']} quarters.\n")

    L.append("## Model outputs\n")
    L.append(f"### Inflation — {bundle.inflation.method}")
    L.append(_fmt_path(bundle.inflation.frame))
    L.append(_gap_flag(bundle.inflation.frame, bundle.var.get("headline_yoy").frame
                       if "headline_yoy" in bundle.var else pd.DataFrame()))
    L.append(f"\n_{bundle.inflation.notes}_\n")

    L.append(f"### GDP — {bundle.gdp.method}")
    L.append(_fmt_path(bundle.gdp.frame, steps=(0, 1, 3)))
    L.append(f"\n_{bundle.gdp.notes}_\n")

    L.append(f"### MPR — {bundle.mpr.method}")
    L.append(f"Current MPR: **{m['current_mpr']}%**. Implied terminal: "
             f"**{bundle.mpr.drivers.get('implied_terminal')}%**.")
    L.append(_fmt_path(bundle.mpr.frame))
    L.append(_gap_flag(bundle.mpr.frame, bundle.var.get("mpr").frame
                       if "mpr" in bundle.var else pd.DataFrame()))
    L.append(f"\n_{bundle.mpr.notes}_\n")

    L.append("### Fixed income (forecast level by tenor)")
    L.append("| Tenor | Method | +1m | +6m | +12m |")
    L.append("|---|---|---|---|---|")
    for tenor, f in bundle.yields.items():
        fr = f.frame
        def g(i): return f"{fr['mean'].iloc[i]:.2f}" if i < len(fr) else "-"
        L.append(f"| {tenor} | {f.method} | {g(0)} | {g(5)} | {g(11)} |")

    L.append("\n## What to scrutinise")
    L.append("1. **Inflation turning point / base effects** — does the SARIMA path "
             "match your view of food, FX pass-through and any CPI rebasing?")
    L.append("2. **MPR path** — the Taylor rule is mechanical; impose your read of "
             "the MPC's reaction function (holds, cuts, magnitude).")
    L.append("3. **Yield curve** — are term premia and the slope sensible given "
             "liquidity, DMO supply and OMO activity?")
    L.append("4. **External drivers (FX & oil)** — yields and the VAR are driven by "
             "the naira and Brent. Sanity-check the implied depreciation and oil "
             "path against your view; override the yield path if you disagree.")
    L.append("5. **VAR divergences** — any ⚠️ above is a flag, not an error; decide "
             "which view you trust and document why.")
    L.append("\n## Your move")
    L.append("Edit `overrides.yaml`: write `analyst_assessment`, optionally set "
             "value overrides, set `analyst_name` and `approved: true`, then run "
             "`python scripts/approve.py " + run_id + "`.")
    return "\n".join(L) + "\n"
