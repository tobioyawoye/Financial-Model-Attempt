"""
Analyst overrides — the human half of the human-in-the-loop gate.

A pending run writes an `overrides.yaml` the analyst edits. It carries:
  * the mandatory free-text assessment (your opinion),
  * the explicit approval flag and your name,
  * optional per-indicator value overrides on the forecast mean.

`apply_overrides` blends your values into each model path continuously:
  - dates you specify replace the model mean exactly;
  - dates between two of your overrides are linearly interpolated;
  - dates outside your override range keep the model path, shifted so it joins
    your nearest override without a jump.
Confidence bands are preserved (width around the new mean is unchanged).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import yaml


@dataclass
class ReviewGateError(Exception):
    message: str

    def __str__(self) -> str:
        return self.message


def make_template(run_id: str, indicators: list[str]) -> dict:
    return {
        "run_id": run_id,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "PENDING",

        # ── 1. YOUR ASSESSMENT (required) ────────────────────────────────────
        # Your read of the latest data and what you changed and why. The model
        # will NOT publish until this is filled in.
        "analyst_assessment": "",

        # ── 2. APPROVAL (required to publish) ────────────────────────────────
        "approved": False,
        "analyst_name": "",

        # ── 3. OVERRIDES (optional) ──────────────────────────────────────────
        # Leave a block empty ({}) to accept the model. To override, map dates
        # to your values, e.g.
        #   mpr: {"2025-07-01": 27.50, "2025-09-01": 27.50}
        #   inflation_headline_yoy: {"2025-12-01": 20.0}
        # Monthly dates are YYYY-MM-01; GDP uses quarter-end dates (YYYY-MM-DD).
        "overrides": {ind: {} for ind in indicators},
    }


def load(path: Path) -> dict:
    with open(path) as fh:
        return yaml.safe_load(fh)


def dump(data: dict, path: Path) -> None:
    with open(path, "w") as fh:
        yaml.safe_dump(data, fh, sort_keys=False, default_flow_style=False)


def validate_gate(ov: dict, review_cfg: dict) -> None:
    """Raise ReviewGateError unless the human-in-the-loop conditions are met."""
    if review_cfg.get("require_explicit_approval", True) and not ov.get("approved"):
        raise ReviewGateError(
            "Not approved: set `approved: true` in overrides.yaml after review.")
    assessment = (ov.get("analyst_assessment") or "").strip()
    if review_cfg.get("require_analyst_assessment", True):
        min_chars = review_cfg.get("min_assessment_chars", 1)
        if len(assessment) < min_chars:
            raise ReviewGateError(
                f"Your `analyst_assessment` must be at least {min_chars} characters "
                f"(got {len(assessment)}). Record your opinion before publishing.")
    if not (ov.get("analyst_name") or "").strip():
        raise ReviewGateError("Set `analyst_name` so the sign-off is attributable.")


def _apply_one(model: pd.DataFrame, points: dict) -> pd.DataFrame:
    if not points:
        return model.copy()
    ov = pd.Series({pd.Timestamp(k): float(v) for k, v in points.items()}).sort_index()
    mean = model["mean"].copy()
    width_up = model["upper"] - model["mean"]
    width_dn = model["mean"] - model["lower"]

    result = mean.copy()
    # Interpolate the analyst values across the index, valid only within [first,last].
    ov_full = ov.reindex(mean.index.union(ov.index)).interpolate("time").reindex(mean.index)
    inside = ov_full.notna()
    result[inside] = ov_full[inside]

    first, last = ov.index.min(), ov.index.max()
    if (mean.index < first).any():
        anchor = mean.reindex([first]).interpolate().iloc[0] if first not in mean.index \
            else mean.loc[first]
        shift = ov.iloc[0] - anchor
        before = mean.index < first
        result[before] = mean[before] + shift
    if (mean.index > last).any():
        anchor = mean.loc[last] if last in mean.index else mean.iloc[-1]
        shift = ov.iloc[-1] - anchor
        after = mean.index > last
        result[after] = mean[after] + shift

    out = pd.DataFrame({"mean": result,
                        "lower": result - width_dn,
                        "upper": result + width_up})
    out.index.name = model.index.name
    return out.round(2)


def apply_overrides(model_frames: dict[str, pd.DataFrame],
                    overrides: dict) -> dict[str, pd.DataFrame]:
    points_by_ind = overrides.get("overrides", {}) or {}
    final = {}
    for name, frame in model_frames.items():
        final[name] = _apply_one(frame, points_by_ind.get(name, {}))
    return final
