from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator


EXPECTED_AI_FEATURE_NAMES = [
    "era5land_temperature_2m_c",
    "era5_dewpoint_temperature_2m_c",
    "era5_total_precipitation",
    "era5_u_component_of_wind_10m",
    "era5_v_component_of_wind_10m",
    "era5land_surface_solar_radiation_downwards",
    "era5land_skin_temperature_c",
    "is_burning",
]

AI_INPUT_TIMESTEPS = 30
AI_INPUT_CHANNELS = 8


class AIGridCellProperties(BaseModel):
    id: str
    observations: list[list[float]]
    timestamps: list[datetime]
    grid_row: int
    grid_col: int

    @model_validator(mode="after")
    def validate_observation_shape(self):
        if len(self.observations) != AI_INPUT_TIMESTEPS:
            raise ValueError(
                f"Expected {AI_INPUT_TIMESTEPS} timesteps, "
                f"received {len(self.observations)}"
            )

        if len(self.timestamps) != AI_INPUT_TIMESTEPS:
            raise ValueError(
                f"Expected {AI_INPUT_TIMESTEPS} timestamps, "
                f"received {len(self.timestamps)}"
            )

        for index, observation in enumerate(self.observations):
            if len(observation) != AI_INPUT_CHANNELS:
                raise ValueError(
                    f"Observation {index} must contain "
                    f"{AI_INPUT_CHANNELS} channels, "
                    f"received {len(observation)}"
                )

            if observation[7] not in (0.0, 1.0):
                raise ValueError(
                    f"Observation {index}: is_burning must be 0 or 1"
                )

        return self


class AIGridCell(BaseModel):
    type: str = "Feature"
    geometry: dict[str, Any]
    properties: AIGridCellProperties


class AIForecastRequest(BaseModel):
    type: str = "FeatureCollection"
    features: list[AIGridCell]

    feature_names: list[str] = Field(
        default_factory=lambda: EXPECTED_AI_FEATURE_NAMES.copy()
    )

    @model_validator(mode="after")
    def validate_feature_shape(self):
        if self.feature_names != EXPECTED_AI_FEATURE_NAMES:
            raise ValueError(
                "Feature names or channel order do not match "
                "the eight-channel ConvLSTM contract"
            )

        for feature in self.features:
            for index, observation in enumerate(
                feature.properties.observations
            ):
                if len(observation) != len(self.feature_names):
                    raise ValueError(
                        f"Observation {index} contains "
                        f"{len(observation)} values; expected "
                        f"{len(self.feature_names)}"
                    )

        return self
