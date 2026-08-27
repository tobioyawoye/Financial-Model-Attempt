"""Load and expose the YAML configuration as a simple attribute object."""
from __future__ import annotations

from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "settings.yaml"


class Config(dict):
    """dict that also allows attribute access and resolves project paths."""

    __getattr__ = dict.get

    def path(self, key: str) -> Path:
        """Resolve a configured path (relative to project root) to an absolute Path."""
        return (ROOT / self["paths"][key]).resolve()


def load_config(path: str | Path = DEFAULT_CONFIG) -> Config:
    with open(path) as fh:
        raw = yaml.safe_load(fh)
    return Config(raw)
