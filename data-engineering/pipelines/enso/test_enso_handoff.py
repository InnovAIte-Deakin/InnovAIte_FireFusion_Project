import importlib.util
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock

import pytest


DE = Path(__file__).resolve().parents[2]
RAW = "SEAS YR TOTAL ANOM\nDJF 2025 26 0.6\n"
PROCESSED = "noaa_cpc_enso_oni_processed_20261222.csv"
MIRROR = "noaa_cpc_enso_oni_20261222.csv"


@pytest.fixture(params=[DE / "fetch_enso.py", Path(__file__).with_name("fetch_enso.py")],
                ids=["workflow_copy", "pipeline_copy"])
def pipeline(request, tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("pipeline", request.param)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in ("RAW_DATA_DIR", "PROCESSED_DATA_DIR", "DICTIONARY_DIR", "DOCS_DIR", "DATASETS_ENSO_DIR"):
        monkeypatch.setattr(module, name, str(tmp_path / name))
    module.datetime = Mock()
    module.datetime.now.return_value = datetime(2026, 12, 22)
    module.subprocess = Mock()
    monkeypatch.setattr(module.urllib.request, "urlretrieve", lambda url, path: Path(path).write_text(RAW))
    return module


@pytest.mark.parametrize("args", [[], ["--enrich"]])
def test_handoff_after_both_writes(pipeline, args):
    processed = Path(pipeline.PROCESSED_DATA_DIR) / PROCESSED
    mirror = Path(pipeline.DATASETS_ENSO_DIR) / MIRROR

    def check_files(*args, **kwargs):
        assert "2025-01" in processed.read_text()
        assert mirror.read_bytes() == processed.read_bytes()

    pipeline.subprocess.run.side_effect = check_files
    pipeline.main(args)
    pipeline.datetime.now.assert_called_once()
    assert (Path(pipeline.RAW_DATA_DIR) / "noaa_cpc_enso_oni_raw_20261222.ascii").read_text() == RAW
    check_files()
    if args:
        script = DE / "pipelines/fire_climate_enrichment/enrich_fire_climate.py"
        pipeline.subprocess.run.assert_called_once_with(
            [sys.executable, str(script), "--enso-file", str(processed)], check=True, cwd=str(DE.parent)
        )
    else:
        pipeline.subprocess.run.assert_not_called()


@pytest.mark.parametrize("stage", ["download", "transform", "processed", "mirror"])
def test_failed_refresh_never_enriches_stale_data(pipeline, stage, monkeypatch):
    pipeline.create_directories()
    processed = Path(pipeline.PROCESSED_DATA_DIR)
    (processed / "noaa_cpc_enso_oni_processed_20260906.csv").write_text("stale")
    if stage == "download":
        monkeypatch.setattr(pipeline.urllib.request, "urlretrieve", Mock(side_effect=OSError))
    elif stage == "transform":
        monkeypatch.setattr(pipeline.pd, "read_csv", Mock(side_effect=ValueError))
    elif stage == "processed":
        (processed / PROCESSED).mkdir()
    else:
        (Path(pipeline.DATASETS_ENSO_DIR) / MIRROR).mkdir()

    with pytest.raises(ValueError if stage == "transform" else OSError):
        pipeline.main(["--enrich"])
    pipeline.subprocess.run.assert_not_called()
