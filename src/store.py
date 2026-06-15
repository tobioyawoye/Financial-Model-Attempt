"""Serialise forecast frames to/from tidy long-format CSV so a pending run can
be reloaded at approval time and published exactly as it was reviewed."""
from __future__ import annotations

from pathlib import Path
import pandas as pd

from .forecast_engine import ForecastBundle


def frames_to_long(frames: dict[str, pd.DataFrame], source: str) -> pd.DataFrame:
    rows = []
    for name, f in frames.items():
        t = f.reset_index().rename(columns={f.index.name or "index": "date"})
        t["indicator"] = name
        t["source"] = source
        rows.append(t)
    out = pd.concat(rows, ignore_index=True)
    return out[["indicator", "date", "mean", "lower", "upper", "source"]]


def long_to_frames(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    out = {}
    for name, g in df.groupby("indicator"):
        frame = g.set_index(pd.to_datetime(g["date"]))[["mean", "lower", "upper"]]
        frame.index.name = "date"
        out[name] = frame.sort_index()
    return out


def bundle_model_frames(bundle: ForecastBundle) -> dict[str, pd.DataFrame]:
    """All structural-model mean/CI frames keyed by indicator name."""
    return bundle.all_indicator_frames()


def bundle_var_frames(bundle: ForecastBundle) -> dict[str, pd.DataFrame]:
    return {f"var_{k}": v.frame for k, v in bundle.var.items() if not v.frame.empty}


def save_long(frames: dict[str, pd.DataFrame], path: Path, source: str) -> None:
    frames_to_long(frames, source).to_csv(path, index=False)


def load_long(path: Path) -> dict[str, pd.DataFrame]:
    return long_to_frames(pd.read_csv(path))
