"""Container-level output contract regression, not a live forecast test."""
import os
from pathlib import Path
import unittest

import numpy as np
import torch
from app.internal.services.model_service import ModelService
from src.models.bushfire.scaler_bundle import load_scaler_bundle
from shared.convlstm_transport import load_spatial_mask


class ConvLSTMContractTests(unittest.TestCase):
    def setUp(self):
        self.service = ModelService.__new__(ModelService)
        path = Path(os.environ["CONVLSTM_GRID_AXES_PATH"])
        with np.load(path) as axes:
            self.service.lats = axes["lats"]
            self.service.lons = axes["lons"]
        bundle = load_scaler_bundle(os.environ["CONVLSTM_SCALER_PATH"])
        self.service.scaler = bundle["scaler"]
        self.service.threshold = bundle["fire_threshold"]
        self.service.device = torch.device("cpu")

    def test_real_axes_and_probability(self):
        service = self.service
        values = np.zeros((service.GRID_HEIGHT, service.GRID_WIDTH))
        values[0, 0] = .97
        feature = service._build_geojson(values).features[0]
        self.assertEqual(feature.properties.risk_factor, 1)
        self.assertAlmostEqual(feature.properties.fire_probability, .97)
        ring = feature.geometry.coordinates[0]
        self.assertEqual(ring[0], [float(service.lons[0]), float(service.lats[0])])
        self.assertEqual(ring[2], [float(service.lons[1]), float(service.lats[1])])
        self.assertEqual(ring[0], ring[-1])

    def test_scale_weather_only(self):
        service = self.service
        service.INPUT_STEPS = 2
        service.GRID_HEIGHT = service.GRID_WIDTH = 2
        values = np.zeros((2, 2, 2, 8), dtype=np.float32)
        values[..., :7] = service.scaler.mean_
        values[0, 0, 0, 7] = 1
        result = service._prepare_input({"input_tensor": values}).cpu().numpy()
        np.testing.assert_allclose(result[0, ..., :7], 0, atol=1e-6)
        np.testing.assert_array_equal(result[0, ..., 7], values[..., 7])

    def test_masked_weather_and_geojson(self):
        service = self.service
        path = Path(os.environ["CONVLSTM_GRID_AXES_PATH"]).with_name("convlstm_historical_2021_mask.txt")
        historical_mask = load_spatial_mask(path)
        self.assertEqual(int(historical_mask.sum()), 14257)
        service._mask = historical_mask
        values = np.full((142, 200), .99)
        self.assertEqual(len(service._build_geojson(values).features), 14257)

        service.INPUT_STEPS = 2
        service.GRID_HEIGHT = service.GRID_WIDTH = 2
        service._mask = np.array([[True, False], [False, True]])
        values = np.zeros((2, 2, 2, 8), dtype=np.float32)
        values[..., :7] = service.scaler.mean_
        values[..., :7][:, ~service._mask] = np.nan
        values[0, 0, 1, 7] = 1
        result = service._prepare_input({"input_tensor": values}).cpu().numpy()
        np.testing.assert_allclose(result[0, ..., :7], 0, atol=1e-6)
        np.testing.assert_array_equal(result[0, ..., 7], values[..., 7])
        values[0, 0, 0, 0] = np.nan
        with self.assertRaises(ValueError):
            service._prepare_input({"input_tensor": values})


if __name__ == "__main__":
    unittest.main()
