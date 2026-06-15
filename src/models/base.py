"""Shared helpers / conventions for forecast models.

Every model returns a `Forecast`: a tidy frame indexed by future period with
columns `mean`, `lower`, `upper` (80% interval by convention), plus a short
human-readable note describing the method and key drivers.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import pandas as pd


@dataclass
class Forecast:
    indicator: str
    frame: pd.DataFrame          # index=future period; cols: mean, lower, upper
    method: str
    drivers: dict = field(default_factory=dict)   # diagnostics for the brief
    notes: str = ""

    def round(self, n: int = 2) -> "Forecast":
        self.frame = self.frame.round(n)
        return self


def empty_forecast(indicator: str, reason: str) -> Forecast:
    """Used when a series has too little history to fit anything."""
    return Forecast(indicator, pd.DataFrame(columns=["mean", "lower", "upper"]),
                    method="unavailable", notes=reason)
