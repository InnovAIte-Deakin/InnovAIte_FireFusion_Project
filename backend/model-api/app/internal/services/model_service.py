import asyncio
import os
from pathlib import Path
from datetime import datetime, timezone

import numpy as np
import torch

from src.models.bushfire.scaler_bundle import load_scaler_bundle
from src.models.bushfire.ts_convlstm_forecaster import (
    MultivariateTSForecaster,
)

from .messaging_service import MessagingService
from ...models.geojson_model import (
    FeatureCollection,
    Feature,
    Geometry,
    Properties,
)
from shared.convlstm_transport import CONTENT_TYPE, decode, validate_window, load_spatial_mask
from shared.tracing import start_consumer_span


class ModelService:
    INPUT_STEPS = 30
    GRID_HEIGHT = 142
    GRID_WIDTH = 200
    INPUT_CHANNELS = 8

    def __init__(self, messaging: MessagingService):
        self.messaging = messaging
        self.device = torch.device("cpu")
        self._mask = load_spatial_mask(os.getenv("CONVLSTM_SPATIAL_MASK_PATH"))

        model_path = Path(
            os.getenv(
                "CONVLSTM_MODEL_PATH",
                "/app/models/bushfire/convlstm_forecaster.pth",
            )
        )
        scaler_path = Path(
            os.getenv(
                "CONVLSTM_SCALER_PATH",
                "/app/models/bushfire/convlstm_scaler.json",
            )
        )
        axes_path = Path(
            os.getenv(
                "CONVLSTM_GRID_AXES_PATH",
                "/app/models/bushfire/convlstm_grid_axes.npz",
            )
        )

        if not axes_path.is_file():
            raise FileNotFoundError(
                f"ConvLSTM grid axes not found: {axes_path}"
            )

        with np.load(axes_path) as axes:
            self.lats = axes["lats"].astype(np.float64)
            self.lons = axes["lons"].astype(np.float64)

        if self.lats.shape != (self.GRID_HEIGHT,):
            raise ValueError(f"Unexpected latitude axis: {self.lats.shape}")

        if self.lons.shape != (self.GRID_WIDTH,):
            raise ValueError(f"Unexpected longitude axis: {self.lons.shape}")

        if not np.isfinite(self.lats).all() or not np.isfinite(self.lons).all():
            raise ValueError("Grid axes contain invalid coordinates.")

        if not model_path.is_file():
            raise FileNotFoundError(
                f"ConvLSTM checkpoint not found: {model_path}"
            )

        if not scaler_path.is_file():
            raise FileNotFoundError(
                f"ConvLSTM scaler not found: {scaler_path}"
            )

        self.model = MultivariateTSForecaster.load(
            str(model_path),
            map_location=self.device,
        )
        self.model.eval()

        self.scaler_bundle = load_scaler_bundle(scaler_path)
        self.scaler = self.scaler_bundle["scaler"]

        expected_features = [
            "era5land_temperature_2m_c",
            "era5_dewpoint_temperature_2m_c",
            "era5_total_precipitation",
            "era5_u_component_of_wind_10m",
            "era5_v_component_of_wind_10m",
            "era5land_surface_solar_radiation_downwards",
            "era5land_skin_temperature_c",
            "is_burning",
        ]
        if (
            self.scaler_bundle["input_channel_order"] != expected_features
            or self.scaler_bundle["input_steps"] != self.INPUT_STEPS
            or tuple(self.scaler_bundle["grid_shape"]) != (self.GRID_HEIGHT, self.GRID_WIDTH)
            or self.scaler_bundle["horizon"] != 1
        ):
            raise ValueError("ConvLSTM scaler metadata does not match the model contract")

        self.threshold = float(self.scaler_bundle["fire_threshold"])
        # The published axes define south-west corners, not cell centres.
        self._get_cell_edges(self.lats)
        self._get_cell_edges(self.lons)

        print(f"Loaded ConvLSTM checkpoint: {model_path}")
        print(f"Loaded ConvLSTM scaler: {scaler_path}")
        print(f"Fire probability threshold: {self.threshold}")

    def _prepare_input(self, payload: dict) -> torch.Tensor:
        if not isinstance(payload, dict) or "input_tensor" not in payload:
            raise ValueError(
                "Invalid forecast message. Expected an object containing "
                "'input_tensor' with shape [30, 142, 200, 8]. "
                "Legacy FireEvent lists cannot be used as ConvLSTM input."
            )

        values = np.array(payload["input_tensor"], dtype=np.float32, copy=True)

        expected_shape = (
            self.INPUT_STEPS,
            self.GRID_HEIGHT,
            self.GRID_WIDTH,
            self.INPUT_CHANNELS,
        )

        if values.shape != expected_shape:
            raise ValueError(
                f"Invalid ConvLSTM input shape: {values.shape}. "
                f"Expected {expected_shape}."
            )

        mask = getattr(self, "_mask", np.ones(expected_shape[1:3], dtype=bool))
        if np.isinf(values).any() or not np.isfinite(values[..., :7][:, mask]).all():
            raise ValueError("ConvLSTM input contains invalid required weather values.")
        if not np.isnan(values[..., :7][:, ~mask]).all():
            raise ValueError("Weather outside spatial footprint must be masked.")

        # The first seven channels are weather features.
        # The eighth channel is the binary is_burning label.
        burning = values[..., 7]

        if not np.isin(burning, [0.0, 1.0]).all():
            raise ValueError(
                "The is_burning channel must contain only 0 or 1."
            )

        weather = values[..., :7].reshape(-1, 7)
        weather = self.scaler.transform(weather)
        # Original training fills unavailable weather only AFTER scaling.
        weather[np.isnan(weather)] = 0.0

        values[..., :7] = weather.reshape(
            self.INPUT_STEPS,
            self.GRID_HEIGHT,
            self.GRID_WIDTH,
            7,
        )

        if not np.isfinite(values).all():
            raise ValueError("Scaled ConvLSTM input contains non-finite values.")

        # ConvLSTM expects [batch, time, height, width, channels].
        return torch.from_numpy(values).unsqueeze(0).to(self.device)

    
    @staticmethod
    def _get_cell_edges(axis: np.ndarray) -> np.ndarray:
        if axis.ndim != 1 or len(axis) < 2:
            raise ValueError("Grid axis must contain at least two coordinates.")

        differences = np.diff(axis)

        if not np.isfinite(axis).all() or not np.all(differences > 0):
            raise ValueError("Grid axis must be finite and strictly ascending.")

        # AI Modelling's README specifies each axis coordinate is the
        # south-west corner; only the final outer edge is extrapolated.
        edges = np.append(axis, axis[-1] + differences[-1])

        return edges

    def _build_geojson(self, probabilities: np.ndarray) -> FeatureCollection:
        if probabilities.shape != (self.GRID_HEIGHT, self.GRID_WIDTH):
            raise ValueError(
                f"Unexpected probability grid: {probabilities.shape}"
            )

        if not np.isfinite(probabilities).all():
            raise ValueError("Prediction contains invalid probabilities.")

        if np.any(probabilities < 0) or np.any(probabilities > 1):
            raise ValueError("Prediction probabilities must be between 0 and 1.")

        lat_edges = self._get_cell_edges(self.lats)
        lon_edges = self._get_cell_edges(self.lons)

        features = []

        mask = getattr(self, "_mask", np.ones(probabilities.shape, dtype=bool))
        rows, cols = np.where((probabilities > self.threshold) & mask)

        for row, col in zip(rows, cols):
            west = float(min(lon_edges[col], lon_edges[col + 1]))
            east = float(max(lon_edges[col], lon_edges[col + 1]))
            south = float(min(lat_edges[row], lat_edges[row + 1]))
            north = float(max(lat_edges[row], lat_edges[row + 1]))

            ring = [[
                [west, south],
                [east, south],
                [east, north],
                [west, north],
                [west, south],
            ]]

            probability = float(probabilities[row, col])
            # The frontend uses 1 for extreme and 5 for very low.
            # Match AI Modelling's probability thresholds exactly.
            risk_factor = 5 - sum(probability >= boundary for boundary in (0.2, 0.4, 0.6, 0.8))

            features.append(
                Feature(
                    type="Feature",
                    geometry=Geometry(
                        type="Polygon",
                        coordinates=ring,
                    ),
                    properties=Properties(
                        risk_factor=risk_factor,
                        fire_probability=probability,
                    ),
                )
            )

        return FeatureCollection(
            type="FeatureCollection",
            features=features,
        )

    async def consume_data_publish_prediction(self, message):
        async with message.process():
            with start_consumer_span(
                "forecast queue consume",
                message.headers,
            ):
                if message.content_type != CONTENT_TYPE:
                    raise ValueError("Legacy or unverified forecast message")
                validate_window(message.headers.get("window_end"), datetime.now(timezone.utc))
                payload = {"input_tensor": decode(message.body, self._mask)}

                input_tensor = self._prepare_input(payload)

                # Run CPU inference without blocking the async event loop.
                def predict():
                    with torch.inference_mode():
                        return self.model.predict(input_tensor)

                probabilities = await asyncio.to_thread(predict)
                validate_window(message.headers.get("window_end"), datetime.now(timezone.utc))

                if isinstance(probabilities, torch.Tensor):
                    probabilities = probabilities.detach().cpu().numpy()

                probabilities = np.asarray(probabilities)

                # Expected output: [batch, horizon, height, width, channels].
                if probabilities.ndim != 5:
                    raise ValueError(
                        "Unexpected ConvLSTM output shape: "
                        f"{probabilities.shape}"
                    )

                grid_probabilities = probabilities[0, 0, :, :, 0]

                if grid_probabilities.shape != (
                    self.GRID_HEIGHT,
                    self.GRID_WIDTH,
                ):
                    raise ValueError(
                        "Unexpected prediction grid shape: "
                        f"{grid_probabilities.shape}"
                    )

                prediction = self._build_geojson(grid_probabilities)

                await self.messaging.publish_prediction(prediction)
