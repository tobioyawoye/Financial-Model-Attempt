"""
Live data fetchers for the market drivers (FX, oil).

Each provider returns a tidy monthly `pandas.Series` (month-start index, value =
monthly average of the daily series). Providers are key-free:

  * FRED   — fredgraph CSV download
  * Yahoo  — v8 finance chart JSON

`fetch_series` tries the configured providers in order and returns the first
that succeeds, raising `FetchError` only if all fail (e.g. every host is blocked
by the network egress policy).
"""
from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone

import pandas as pd

UA = "Mozilla/5.0 (compatible; NigeriaMacroModel/1.0)"
TIMEOUT = 20


class FetchError(RuntimeError):
    pass


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise FetchError(f"HTTP {e.code} from {url}") from e
    except Exception as e:  # URLError, timeouts, blocked hosts
        raise FetchError(f"could not reach {url}: {e}") from e


def _to_monthly(daily: pd.Series) -> pd.Series:
    daily = daily.dropna().sort_index()
    m = daily.resample("MS").mean().round(2)
    m.index.name = "date"
    return m


def fetch_fred(series_id: str, start: str, base: str) -> pd.Series:
    raw = _get(f"{base}?id={series_id}&cosd={start}")
    df = pd.read_csv(io.BytesIO(raw))
    # FRED CSV: first col is the date, second is the value (older API used
    # 'DATE'; newer uses 'observation_date'). Missing obs are '.'.
    date_col, val_col = df.columns[0], df.columns[1]
    df[date_col] = pd.to_datetime(df[date_col])
    df[val_col] = pd.to_numeric(df[val_col], errors="coerce")
    return _to_monthly(df.set_index(date_col)[val_col])


def fetch_yahoo(symbol: str, start: str, base: str) -> pd.Series:
    p1 = int(pd.Timestamp(start).timestamp())
    p2 = int(datetime.now(timezone.utc).timestamp())
    url = f"{base}/{symbol}?period1={p1}&period2={p2}&interval=1d"
    payload = json.loads(_get(url))
    result = payload["chart"]["result"][0]
    ts = result["timestamp"]
    closes = result["indicators"]["quote"][0]["close"]
    s = pd.Series(closes, index=pd.to_datetime(ts, unit="s"))
    return _to_monthly(s)


def fetch_series(name: str, spec: dict, fetch_cfg: dict) -> pd.Series:
    """Try each configured provider in order; return the first that works."""
    errors = []
    for prov in spec["providers"]:
        try:
            if prov["source"] == "fred":
                return fetch_fred(prov["id"], fetch_cfg["start"], fetch_cfg["fred_base"])
            if prov["source"] == "yahoo":
                return fetch_yahoo(prov["id"], fetch_cfg["start"], fetch_cfg["yahoo_base"])
            errors.append(f"{prov}: unknown source")
        except FetchError as e:
            errors.append(f"{prov['source']}/{prov['id']}: {e}")
    raise FetchError(f"all providers failed for '{name}':\n  - "
                     + "\n  - ".join(errors))
