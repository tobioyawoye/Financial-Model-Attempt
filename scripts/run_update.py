"""
STEP 1 of the human-in-the-loop workflow: draft a forecast update.

Run this after fresh macro data/news (you've updated data/raw/*.csv). It fits
all models and writes a PENDING run — a draft Excel, a review brief and an
overrides.yaml — but publishes nothing. You then review and approve.

    python scripts/run_update.py
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml
from src.config import load_config
from src.forecast_engine import run_forecast
from src import store, overrides as ov
from src.review_brief import build_brief
from src.excel_export import build_workbook


def main() -> None:
    cfg = load_config()
    run_id = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")
    pending = cfg.path("pending") / run_id
    pending.mkdir(parents=True, exist_ok=True)

    print(f"Running models...  (run_id={run_id})")
    bundle = run_forecast(cfg)

    model_frames = store.bundle_model_frames(bundle)
    var_frames = store.bundle_var_frames(bundle)

    # Persist the model output so approval publishes exactly what was reviewed.
    store.save_long(model_frames, pending / "model_forecast.csv", source="model")
    if var_frames:
        store.save_long(var_frames, pending / "var_crosscheck.csv", source="var")
    with open(pending / "meta.yaml", "w") as fh:
        yaml.safe_dump(bundle.meta, fh, sort_keys=False)

    # Overrides template (the analyst's input file) + review brief.
    template = ov.make_template(run_id, list(model_frames.keys()))
    ov.dump(template, pending / "overrides.yaml")
    (pending / "review_brief.md").write_text(build_brief(bundle, run_id))

    # DRAFT workbook (model only; no analyst path yet).
    build_workbook(pending / f"DRAFT_{run_id}.xlsx",
                   model_frames=model_frames, final_frames=model_frames,
                   var_frames=var_frames, bundle=bundle, overrides=template,
                   cfg=cfg, show_final=False)

    print(f"\nPENDING run created: {pending}")
    print("  - review_brief.md      <- read this first")
    print("  - overrides.yaml       <- write your assessment + any overrides")
    print(f"  - DRAFT_{run_id}.xlsx  <- draft workbook")
    print("\nNext:")
    print(f"  1) open and read forecasts/pending/{run_id}/review_brief.md")
    print(f"  2) edit forecasts/pending/{run_id}/overrides.yaml "
          "(assessment, approved: true, analyst_name)")
    print(f"  3) python scripts/approve.py {run_id}")


if __name__ == "__main__":
    main()
