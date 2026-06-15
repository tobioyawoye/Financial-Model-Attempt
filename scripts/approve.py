"""
STEP 2 of the human-in-the-loop workflow: publish an approved forecast.

This refuses to publish unless YOU have, in the pending overrides.yaml:
  * written an `analyst_assessment` (your opinion), and
  * set `approved: true` with your `analyst_name`.

It then applies your overrides to the reviewed model output and writes the
official workbook + CSVs to forecasts/approved/, updates 'latest', and appends
to CHANGELOG.md.

    python scripts/approve.py <run_id>
"""
from __future__ import annotations

import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml
from src.config import load_config
from src.data_loader import load_macro_data
from src import store, overrides as ov
from src.excel_export import build_workbook


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Usage: python scripts/approve.py <run_id>")
    run_id = sys.argv[1]
    cfg = load_config()
    pending = cfg.path("pending") / run_id
    if not pending.exists():
        sys.exit(f"No pending run at {pending}")

    signed = ov.load(pending / "overrides.yaml")

    # --- THE GATE -----------------------------------------------------------
    try:
        ov.validate_gate(signed, cfg["review"])
    except ov.ReviewGateError as e:
        sys.exit(f"\n  BLOCKED: {e}\n  Edit {pending/'overrides.yaml'} and retry.\n")

    # Reload the exact model output that was reviewed, then apply overrides.
    model_frames = store.load_long(pending / "model_forecast.csv")
    var_path = pending / "var_crosscheck.csv"
    var_frames = store.load_long(var_path) if var_path.exists() else {}
    final_frames = ov.apply_overrides(model_frames, signed)

    with open(pending / "meta.yaml") as fh:
        meta = yaml.safe_load(fh)
    bundle = SimpleNamespace(data=load_macro_data(cfg), meta=meta)

    # --- Publish ------------------------------------------------------------
    approved = cfg.path("approved") / run_id
    approved.mkdir(parents=True, exist_ok=True)
    store.save_long(model_frames, approved / "model_forecast.csv", source="model")
    store.save_long(final_frames, approved / "final_forecast.csv", source="final")
    ov.dump(signed, approved / "overrides.yaml")
    if (pending / "review_brief.md").exists():
        shutil.copy(pending / "review_brief.md", approved / "review_brief.md")

    xlsx_name = f"Nigeria_Macro_Model_{run_id}.xlsx"
    build_workbook(approved / xlsx_name,
                   model_frames=model_frames, final_frames=final_frames,
                   var_frames=var_frames, bundle=bundle, overrides=signed,
                   cfg=cfg, show_final=True)

    # 'latest' convenience pointer.
    latest = cfg.path("approved") / "latest"
    latest.mkdir(parents=True, exist_ok=True)
    shutil.copy(approved / xlsx_name, latest / "Nigeria_Macro_Model_latest.xlsx")
    store.save_long(final_frames, latest / "final_forecast.csv", source="final")

    # Changelog (newest entry first, under a stable header).
    changelog = cfg.path("approved") / "CHANGELOG.md"
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    n_over = sum(len(v) for v in (signed.get("overrides") or {}).values())
    header = "# Forecast change log\n\n"
    entry = (f"## {run_id}\n- Published: {stamp}\n"
             f"- Analyst: {signed.get('analyst_name')}\n"
             f"- Overrides applied: {n_over}\n"
             f"- Assessment: {signed.get('analyst_assessment')}\n\n")
    body = changelog.read_text()[len(header):] if changelog.exists() else ""
    changelog.write_text(header + entry + body)

    print(f"\n  PUBLISHED: {approved/xlsx_name}")
    print(f"  Overrides applied: {n_over}")
    print(f"  Latest -> {latest/'Nigeria_Macro_Model_latest.xlsx'}")
    print(f"  Changelog updated: {changelog}")


if __name__ == "__main__":
    main()
