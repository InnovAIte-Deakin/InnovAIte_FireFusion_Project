from pathlib import Path

import pandas as pd
import pytest

import enrich_fire_climate as pipeline


HEADER = "record_year_month,oni_anomaly,enso_phase,oni_lag6m\n"


@pytest.mark.parametrize("absolute", [False, True])
def test_cli_uses_selected_snapshot(tmp_path, monkeypatch, absolute):
    monkeypatch.chdir(tmp_path)
    stale = Path("data-engineering/data/processed/noaa_cpc_enso_oni_processed_20260906.csv")
    stale.parent.mkdir(parents=True)
    stale.write_text(HEADER + "2025-01,-0.8,La Nina,0.3\n")
    selected = stale.with_name("noaa_cpc_enso_oni_processed_20250201.csv")
    selected.write_text(HEADER + "2025-01,0.7,El Nino,\n")
    pipeline.FIRE_FILE.parent.mkdir(parents=True)
    pipeline.FIRE_FILE.write_text("location_id,fire_datetime\n1,2025-01-10\n")
    pipeline.WEATHER_FILE.parent.mkdir(parents=True)
    pipeline.WEATHER_FILE.write_text(
        "location_id,temperature_c,wind_speed_kmh,relative_humidity,source_system\n"
        "1,25,10,50,test\n"
    )

    pipeline.cli(["--enso-file", str(selected.resolve() if absolute else selected)])

    output = pd.read_csv(pipeline.OUTPUT_FILE)
    assert output.oni_anomaly.tolist() == [0.7]
    assert output.oni_lag6m.isna().all()


@pytest.mark.parametrize("contents, expected", [
    (None, "missing.csv"),
    ("", "invalid.csv"),
    (HEADER, "no ENSO records"),
    ("record_year_month,oni_anomaly\n2025-01,1.0\n", "oni_lag6m"),
    (HEADER + '"unclosed', "invalid.csv"),
    (HEADER + "2025-13,0.7,El Nino,\n", "record_year_month"),
    (HEADER + "2025-01,0.7,El Nino,broken\n", "invalid.csv"),
])
def test_bad_snapshot_fails_before_other_inputs(tmp_path, monkeypatch, capsys, contents, expected):
    monkeypatch.chdir(tmp_path)
    filename = "missing.csv" if contents is None else "invalid.csv"
    if contents is not None:
        Path(filename).write_text(contents)
    with pytest.raises(SystemExit) as error:
        pipeline.cli(["--enso-file", filename])
    assert error.value.code == 2
    assert expected in capsys.readouterr().err
    assert not pipeline.OUTPUT_FILE.exists()


def test_unreadable_anomaly_leaves_other_months_available(tmp_path):
    snapshot = tmp_path / "readings.csv"
    snapshot.write_text(HEADER + "2025-06,0.6,El Nino,\n2025-07,unknown,Neutral,\n")

    readings = pipeline.load_enso(snapshot)

    assert readings.loc[0, "oni_anomaly"] == 0.6
    assert pd.isna(readings.loc[1, "oni_anomaly"])


def test_cli_requires_snapshot(capsys):
    with pytest.raises(SystemExit) as error:
        pipeline.cli([])
    assert error.value.code == 2
    assert "--enso-file" in capsys.readouterr().err
