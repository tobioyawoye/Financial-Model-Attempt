"""
Build the Excel deliverable: a dashboard plus per-indicator tabs that stitch
together history, the model forecast, and (after review) the analyst-approved
final path with confidence bands and a chart.
"""
from __future__ import annotations

from pathlib import Path
import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .data_loader import MacroData

HEADER = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
TITLE = Font(bold=True, size=14)
SUB = Font(italic=True, size=9, color="666666")
PCT = "0.00"

# indicator -> (nice label, tab group)
LABELS = {
    "inflation_headline_yoy": "Headline inflation (% YoY)",
    "gdp_growth_yoy": "Real GDP growth (% YoY)",
    "mpr": "Monetary Policy Rate (%)",
    "t91": "T-bill 91d (%)", "t182": "T-bill 182d (%)", "t364": "T-bill 364d (%)",
    "omo_rate": "OMO rate (%)",
    "y2": "FGN bond 2yr (%)", "y3": "FGN bond 3yr (%)", "y5": "FGN bond 5yr (%)",
    "y7": "FGN bond 7yr (%)", "y10": "FGN bond 10yr (%)",
}


def _history_series(data: MacroData, indicator: str) -> pd.Series:
    if indicator == "inflation_headline_yoy":
        return data.inflation["headline_yoy"]
    if indicator == "gdp_growth_yoy":
        return data.gdp["gdp_growth_yoy"]
    if indicator == "mpr":
        return data.monthly["mpr"]
    if indicator in ("t91", "t182", "t364"):
        return data.tbills[indicator]
    if indicator == "omo_rate":
        return data.omo["omo_rate"]
    if indicator.startswith("y"):
        return data.bonds[indicator]
    return pd.Series(dtype=float)


def _style_header(ws, row: int, ncols: int) -> None:
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = HEADER
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center")


def _indicator_sheet(wb, indicator, model, final, data, show_final):
    ws = wb.create_sheet(LABELS.get(indicator, indicator)[:31])
    ws["A1"] = LABELS.get(indicator, indicator)
    ws["A1"].font = TITLE
    ws["A2"] = "History (actual) + forecast. Bands are 80% intervals."
    ws["A2"].font = SUB

    hist = _history_series(data, indicator).dropna().tail(24)
    headers = ["Date", "Actual", "Model", "Model low", "Model high"]
    if show_final:
        headers += ["FINAL (approved)"]
    hrow = 4
    for j, h in enumerate(headers, 1):
        ws.cell(row=hrow, column=j, value=h)
    _style_header(ws, hrow, len(headers))

    r = hrow + 1
    for dt, v in hist.items():
        ws.cell(row=r, column=1, value=pd.Timestamp(dt).date())
        ws.cell(row=r, column=2, value=round(float(v), 2)).number_format = PCT
        r += 1
    for dt in model.index:
        ws.cell(row=r, column=1, value=pd.Timestamp(dt).date())
        ws.cell(row=r, column=3, value=float(model.loc[dt, "mean"])).number_format = PCT
        ws.cell(row=r, column=4, value=float(model.loc[dt, "lower"])).number_format = PCT
        ws.cell(row=r, column=5, value=float(model.loc[dt, "upper"])).number_format = PCT
        if show_final and dt in final.index:
            ws.cell(row=r, column=6, value=float(final.loc[dt, "mean"])).number_format = PCT
        r += 1
    last = r - 1

    # Line chart: actual vs model (and final if present).
    chart = LineChart()
    chart.title = LABELS.get(indicator, indicator)
    chart.height, chart.width = 8, 18
    data_ref = Reference(ws, min_col=2, max_col=len(headers), min_row=hrow, max_row=last)
    cats = Reference(ws, min_col=1, min_row=hrow + 1, max_row=last)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cats)
    ws.add_chart(chart, f"{get_column_letter(len(headers) + 2)}4")

    ws.column_dimensions["A"].width = 13
    return ws


def _dashboard(wb, model, final, bundle, overrides, show_final):
    ws = wb.create_sheet("Dashboard", 0)
    ws["A1"] = "Nigeria Macro Forecast — Dashboard"
    ws["A1"].font = TITLE
    meta = bundle.meta
    ws["A2"] = (f"Run {overrides.get('run_id', '-')} | current MPR "
                f"{meta.get('current_mpr')}% | horizon {meta.get('horizon_months')}m")
    ws["A2"].font = SUB

    status = "APPROVED" if show_final else "DRAFT (pending analyst review)"
    ws["A3"] = f"Status: {status}"
    ws["A3"].font = Font(bold=True,
                         color="2E7D32" if show_final else "C62828")

    headers = ["Indicator", "Latest actual", "+3m", "+6m", "+12m / +4q"]
    hrow = 5
    for j, h in enumerate(headers, 1):
        ws.cell(row=hrow, column=j, value=h)
    _style_header(ws, hrow, len(headers))

    use = final if show_final else model
    r = hrow + 1
    for ind in LABELS:
        if ind not in use:
            continue
        frame = use[ind]
        hist = _history_series(bundle.data, ind).dropna()
        ws.cell(row=r, column=1, value=LABELS[ind])
        ws.cell(row=r, column=2,
                value=round(float(hist.iloc[-1]), 2) if len(hist) else None).number_format = PCT
        for col, step in ((3, 2), (4, 5), (5, len(frame) - 1)):
            if step < len(frame):
                ws.cell(row=r, column=col,
                        value=float(frame["mean"].iloc[step])).number_format = PCT
        r += 1

    # Analyst assessment block.
    r += 2
    ws.cell(row=r, column=1, value="Analyst assessment").font = Font(bold=True)
    r += 1
    assessment = overrides.get("analyst_assessment") or "(pending — not yet reviewed)"
    cell = ws.cell(row=r, column=1, value=assessment)
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=r, start_column=1, end_row=r + 5, end_column=5)
    r += 7
    ws.cell(row=r, column=1,
            value=f"Signed off by: {overrides.get('analyst_name') or '-'}").font = SUB

    widths = [34, 14, 10, 10, 14]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _var_sheet(wb, var_frames):
    if not var_frames:
        return
    ws = wb.create_sheet("VAR cross-check")
    ws["A1"] = "VAR cross-check (independent second opinion)"
    ws["A1"].font = TITLE
    ws["A2"] = "Joint dynamics of inflation, MPR and the 364d bill."
    ws["A2"].font = SUB
    col = 1
    for name, frame in var_frames.items():
        ws.cell(row=4, column=col, value=name.replace("var_", "VAR "))
        ws.cell(row=4, column=col).font = Font(bold=True)
        ws.cell(row=5, column=col, value="date")
        ws.cell(row=5, column=col + 1, value="mean")
        r = 6
        for dt in frame.index:
            ws.cell(row=r, column=col, value=pd.Timestamp(dt).date())
            ws.cell(row=r, column=col + 1,
                    value=float(frame.loc[dt, "mean"])).number_format = PCT
            r += 1
        col += 3


def _assumptions_sheet(wb, cfg):
    ws = wb.create_sheet("Assumptions")
    ws["A1"] = "Key model assumptions (from config/settings.yaml)"
    ws["A1"].font = TITLE
    rows = [
        ("CBN inflation target (%)", cfg["inflation"]["cbn_target"]),
        ("Potential GDP growth (%)", cfg["gdp"]["potential_growth"]),
        ("Neutral real rate r* (%)", cfg["mpr"]["taylor"]["r_star"]),
        ("Taylor inflation weight", cfg["mpr"]["taylor"]["inflation_weight"]),
        ("Taylor output-gap weight", cfg["mpr"]["taylor"]["output_gap_weight"]),
        ("MPR step grid (bps)", cfg["mpr"]["step_bps"]),
        ("Max MPR move / meeting (bps)", cfg["mpr"]["max_move_per_meeting_bps"]),
        ("Horizon (months)", cfg["horizon"]["months"]),
        ("Horizon (quarters)", cfg["horizon"]["quarters"]),
    ]
    for i, (k, v) in enumerate(rows, 3):
        ws.cell(row=i, column=1, value=k)
        ws.cell(row=i, column=2, value=v)
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 14


def build_workbook(path: Path, *, model_frames, final_frames, var_frames,
                   bundle, overrides, cfg, show_final: bool) -> None:
    wb = Workbook()
    wb.remove(wb.active)  # drop default sheet; dashboard inserts at 0
    _dashboard(wb, model_frames, final_frames, bundle, overrides, show_final)
    for ind in LABELS:
        if ind in model_frames:
            _indicator_sheet(wb, ind, model_frames[ind],
                             final_frames.get(ind, model_frames[ind]),
                             bundle.data, show_final)
    _var_sheet(wb, var_frames)
    _assumptions_sheet(wb, cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
