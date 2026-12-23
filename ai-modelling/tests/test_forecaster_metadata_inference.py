"""Regression checks for saved ConvLSTM inference metadata."""
from pathlib import Path
from types import SimpleNamespace
import sys

import numpy as np
import pytest
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api.inference.bushfire_forecaster import predict_bushfire_forecast


class StubForecaster:
    def eval(self):
        return self

    def predict(self, tensor):
        return torch.full((tensor.shape[0], 1, tensor.shape[2], tensor.shape[3], 1), 0.7)


def bundle(**overrides):
    metadata = {
        "input_steps": 2,
        "horizon": 1,
        "grid_shape": [1, 1],
        "weather_features": ["temp", "wind"],
        "input_channel_order": ["temp", "wind", "is_burning"],
        "fire_threshold": 0.8,
    }
    metadata.update(overrides)
    return SimpleNamespace(metadata=metadata, model_id="test-forecaster", model=StubForecaster(), scaler=None, device=torch.device("cpu"))


def request(feature_names=None):
    payload = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [144.96, -37.81]},
            "properties": {"id": "cell", "observations": [[20, 3, 0], [21, 4, 1]]},
        }],
    }
    if feature_names is not None:
        payload["feature_names"] = feature_names
    return payload


def test_saved_threshold_used_in_forecast():
    result = predict_bushfire_forecast(request(["temp", "wind", "is_burning"]), bundle())
    props = result["features"][0]["properties"]
    assert props["fire_threshold"] == pytest.approx(0.8)
    assert props["fire_probability"] == pytest.approx([0.7])
    assert props["is_burning_predicted"] == [False]


def test_saved_channel_order_checked():
    with pytest.raises(ValueError, match="feature_names mismatch"):
        predict_bushfire_forecast(request(["wind", "temp", "is_burning"]), bundle())


@pytest.mark.parametrize("missing_key", ["weather_features", "input_channel_order", "fire_threshold"])
def test_missing_required_metadata_rejected(missing_key):
    loaded = bundle()
    del loaded.metadata[missing_key]
    with pytest.raises(ValueError, match="Missing required forecaster metadata"):
        predict_bushfire_forecast(request(), loaded)


def test_inconsistent_channel_metadata_rejected():
    with pytest.raises(ValueError, match="input_channel_order does not match"):
        predict_bushfire_forecast(request(), bundle(input_channel_order=["wind", "temp", "is_burning"]))
