"""Smoke + behaviour tests for the forecast pipeline and the review gate."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import load_config
from src.forecast_engine import run_forecast
from src import overrides as ov


@pytest.fixture(scope="module")
def bundle():
    return run_forecast(load_config())


def test_core_forecasts_have_horizon(bundle):
    cfg = load_config()
    h = cfg["horizon"]["months"]
    assert len(bundle.inflation.frame) == h
    assert len(bundle.mpr.frame) == h
    assert len(bundle.gdp.frame) == cfg["horizon"]["quarters"]
    for col in ("mean", "lower", "upper"):
        assert col in bundle.inflation.frame.columns


def test_yields_cover_all_tenors(bundle):
    cfg = load_config()
    ins = cfg["yields"]["instruments"]
    expected = ins["tbills"] + ins["omo"] + ins["bonds"]
    assert set(expected) == set(bundle.yields.keys())


def test_confidence_band_ordering(bundle):
    f = bundle.inflation.frame
    assert (f["lower"] <= f["mean"]).all()
    assert (f["mean"] <= f["upper"]).all()


def test_override_pins_specified_dates(bundle):
    model = {"mpr": bundle.mpr.frame}
    dt = bundle.mpr.frame.index[1]
    signed = {"overrides": {"mpr": {str(pd.Timestamp(dt).date()): 27.5}}}
    final = ov.apply_overrides(model, signed)
    assert final["mpr"].loc[dt, "mean"] == pytest.approx(27.5, abs=0.01)


def test_gate_blocks_without_approval():
    cfg = load_config()["review"]
    with pytest.raises(ov.ReviewGateError):
        ov.validate_gate({"approved": False, "analyst_assessment": "x" * 50,
                          "analyst_name": "A"}, cfg)


def test_gate_blocks_short_assessment():
    cfg = load_config()["review"]
    with pytest.raises(ov.ReviewGateError):
        ov.validate_gate({"approved": True, "analyst_assessment": "ok",
                          "analyst_name": "A"}, cfg)


def test_gate_passes_when_complete():
    cfg = load_config()["review"]
    ov.validate_gate({"approved": True, "analyst_assessment": "y" * 60,
                      "analyst_name": "A"}, cfg)  # should not raise
