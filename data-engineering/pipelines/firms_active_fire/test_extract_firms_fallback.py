"""
Tests for what extract_firms.main() does when NASA gives us nothing.

Real detections and generated sample data must never be mixed up in the
shared Fire_Incident_Record table. The loader is replaced with a fake that
just records what it was asked to load, so no database is needed.
"""
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_firms  # noqa: E402

VICTORIA = gpd.GeoDataFrame(geometry=[box(140.0, -40.0, 151.0, -33.0)], crs="EPSG:4326")


class FakeLoader:
    def __init__(self):
        self.calls = []

    def __call__(self, df, attempted, succeeded, record_type="ACTIVE", source="NASA_FIRMS"):
        self.calls.append({"rows": len(df), "succeeded": list(succeeded), "source": source})


def live_row():
    return {
        "latitude": -37.5, "longitude": 145.2, "bright_ti4": 330.0, "scan": 0.5, "track": 0.5,
        "acq_date": "2026-12-07", "acq_time": "0342", "satellite": "N", "instrument": "VIIRS",
        "confidence": "n", "version": "2.0NRT", "bright_ti5": 300.0, "frp": 5.0, "daynight": "D",
        "source_product": "VIIRS_SNPP_NRT",
    }


def run(fetch_result, monkeypatch, allow_sample=False):
    if allow_sample:
        monkeypatch.setenv("FIRMS_ALLOW_SAMPLE_DATA", "1")
    else:
        monkeypatch.delenv("FIRMS_ALLOW_SAMPLE_DATA", raising=False)
    loader = FakeLoader()
    code = extract_firms.main(fetch=lambda: fetch_result, loader=loader, boundary=VICTORIA)
    return code, loader.calls


def test_all_sources_failing_loads_nothing_and_fails(monkeypatch):
    """The Dec 7 case: no sample rows go into the shared table."""
    code, calls = run((None, ["A", "B", "C"], []), monkeypatch)
    assert code == 1
    assert calls == [{"rows": 0, "succeeded": [], "source": "NASA_FIRMS"}]


def test_quiet_day_with_zero_detections_is_not_replaced_by_samples(monkeypatch):
    empty = pd.DataFrame(columns=list(live_row()))
    code, calls = run((empty, ["A"], ["A"]), monkeypatch)
    assert code == 0
    assert calls == [{"rows": 0, "succeeded": ["A"], "source": "NASA_FIRMS"}]


def test_live_data_is_loaded_as_nasa_firms(monkeypatch):
    code, calls = run((pd.DataFrame([live_row()]), ["A"], ["A"]), monkeypatch)
    assert code == 0
    assert calls == [{"rows": 1, "succeeded": ["A"], "source": "NASA_FIRMS"}]


def test_sample_data_only_when_asked_and_clearly_labelled(monkeypatch):
    code, calls = run((None, ["A"], []), monkeypatch, allow_sample=True)
    assert code == 0
    assert len(calls) == 1
    assert calls[0]["source"] == "SAMPLE_DATA"
    assert calls[0]["succeeded"] == ["SAMPLE_DATA"]
    assert calls[0]["rows"] > 0
