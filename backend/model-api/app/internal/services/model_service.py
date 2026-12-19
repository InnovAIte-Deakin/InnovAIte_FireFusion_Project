import asyncio
import json
import os
from pathlib import Path

import joblib
import numpy as np
import torch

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
from shared.tracing import start_consumer_span


class ModelService:
    INPUT_STEPS = 30
    GRID_HEIGHT = 142
    GRID_WIDTH = 200
    INPUT_CHANNELS = 8
    FIRE_THRESHOLD = 0.877643346786499

    def __init__(self, messaging: MessagingService):
        self.messaging = messaging
        self.device = torch.device("cpu")

        model_path = Path(
            os.getenv(
                "CONVLSTM_MODEL_PATH",
                "/app/models/bushfire/convlstm_forecaster.pth",
            )
        )
        scaler_path = Path(
            os.getenv(
                "CONVLSTM_SCALER_PATH",
                "/app/models/bushfire/convlstm_scaler.pkl",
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

        self.scaler_bundle = joblib.load(scaler_path)
        self.scaler = self.scaler_bundle["scaler"]

        expected_features = self.scaler_bundle.get("weather_features")
        if not expected_features or len(expected_features) != 7:
            raise ValueError(
                "ConvLSTM scaler must define exactly seven weather features."
            )

        self.threshold = float(
            self.scaler_bundle.get(
                "fire_threshold",
                self.FIRE_THRESHOLD,
            )
        )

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

        values = np.asarray(payload["input_tensor"], dtype=np.float32)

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

        if not np.isfinite(values).all():
            raise ValueError("ConvLSTM input contains NaN or infinite values.")

        # The first seven channels are weather features.
        # The eighth channel is the binary is_burning label.
        burning = values[..., 7]

        if not np.isin(burning, [0.0, 1.0]).all():
            raise ValueError(
                "The is_burning channel must contain only 0 or 1."
            )

        weather = values[..., :7].reshape(-1, 7)
        weather = self.scaler.transform(weather)

        values[..., :7] = weather.reshape(
            self.INPUT_STEPS,
            self.GRID_HEIGHT,
            self.GRID_WIDTH,
            7,
        )

        # ConvLSTM expects [batch, time, height, width, channels].
        return torch.from_numpy(values).unsqueeze(0).to(self.device)

    
    @staticmethod
    def _get_cell_edges(axis: np.ndarray) -> np.ndarray:
        if axis.ndim != 1 or len(axis) < 2:
            raise ValueError("Grid axis must contain at least two coordinates.")

        differences = np.diff(axis)

        if not (np.all(differences > 0) or np.all(differences < 0)):
            raise ValueError("Grid axis must be strictly monotonic.")

        edges = np.empty(len(axis) + 1, dtype=np.float64)
        edges[1:-1] = (axis[:-1] + axis[1:]) / 2
        edges[0] = axis[0] - differences[0] / 2
        edges[-1] = axis[-1] + differences[-1] / 2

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

        rows, cols = np.where(probabilities >= self.threshold)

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

            risk_factor = min(
                5,
                max(1, int(np.ceil(float(probabilities[row, col]) * 5))),
            )

            features.append(
                Feature(
                    type="Feature",
                    geometry=Geometry(
                        type="Polygon",
                        coordinates=ring,
                    ),
                    properties=Properties(
                        risk_factor=risk_factor,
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
                payload = json.loads(message.body.decode("utf-8"))

                input_tensor = self._prepare_input(payload)

                # Run CPU inference without blocking the async event loop.
                with torch.inference_mode():
                    probabilities = await asyncio.to_thread(
                        self.model.predict,
                        input_tensor,
                    )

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