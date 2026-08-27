"""
Fetch the latest market-driver data (FX, Brent) and merge it into data/raw/.

This is the live-fetch step that feeds the scheduled trigger. It only touches the
auto-fetchable market series; NBS/CBN figures (CPI, GDP, MPR, auctions) stay
manual. New/updated months are merged in (the latest, possibly partial, month is
refreshed). It NEVER forecasts or publishes — run scripts/run_update.py next.

    python scripts/update_data.py

Exit codes: 0 if at least one series updated (or already current); 1 if every
source was unreachable (e.g. hosts not on the network egress allowlist).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
from src.config import load_config
from src.fetchers import fetch_series, FetchError


def _merge(path: Path, column: str, fresh: pd.Series) -> tuple[int, str]:
    """Merge a freshly-fetched monthly series into a raw CSV. Returns (n_new, msg)."""
    fresh = fresh.rename(column)
    if path.exists():
        existing = pd.read_csv(path, parse_dates=["date"]).set_index("date")[column]
        n_new = len(fresh.index.difference(existing.index))
        all_idx = existing.index.union(fresh.index)
        merged = existing.reindex(all_idx)
        merged.loc[fresh.index] = fresh.values   # fresh wins on any overlap
    else:
        merged, n_new = fresh, len(fresh)
    merged = merged.sort_index()
    merged.index.name = "date"
    merged.to_frame(column).to_csv(path)
    last = merged.index.max().date()
    return n_new, f"-> {path.name}: {n_new} new month(s), latest {last} = {merged.iloc[-1]:.2f}"


def main() -> None:
    cfg = load_config()
    fetch_cfg = cfg["fetch"]
    raw = cfg.path("raw_data")

    any_ok = False
    for name, spec in fetch_cfg["series"].items():
        try:
            series = fetch_series(name, spec, fetch_cfg)
        except FetchError as e:
            print(f"!! {name}: SKIPPED — {e}")
            continue
        _, msg = _merge(raw / spec["file"], spec["column"], series)
        print(f"   {name} {msg}")
        any_ok = True

    if not any_ok:
        print("\nNo series could be fetched. If running inside Claude Code on the "
              "web, add the data hosts to your environment's network egress "
              "allowlist (see config/settings.yaml -> fetch). GitHub Actions "
              "runners have open network access.")
        sys.exit(1)
    print("\nData updated. Next: python scripts/run_update.py")


if __name__ == "__main__":
    main()
