from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class FireRiskSourceRecord(BaseModel):
    """
    One Data Engineering observation prepared by the Aggregator
    for the Fire Risk Map AI integration.

    Fields remain nullable at this boundary because the Data
    Engineering dataset may contain incomplete observations.

    AIRequestBuilder validates required weather features, timestamps,
    grid indices and fire-state labels before sending requests.
    """

    model_config = ConfigDict(extra="ignore")

    location_id: int

    time_id: int | None = None

    datetime_record: datetime | None = None

    grid_latitude: float
    grid_longitude: float

    grid_row: int | None = None
    grid_col: int | None = None

    region_name: str | None = None

    # Seven ERA5 weather features.
    era5land_temperature_2m_c: float | None = None
    era5_dewpoint_temperature_2m_c: float | None = None
    era5_total_precipitation: float | None = None
    era5_u_component_of_wind_10m: float | None = None
    era5_v_component_of_wind_10m: float | None = None
    era5land_surface_solar_radiation_downwards: float | None = None
    era5land_skin_temperature_c: float | None = None

    # Exact-time fire occurrence label:
    # 1 = burning
    # 0 = confirmed not burning
    # None = unknown / no matching observation
    is_burning: int | None = Field(default=None, ge=0, le=1)