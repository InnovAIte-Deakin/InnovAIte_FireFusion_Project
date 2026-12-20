"""Raw, unscaled ConvLSTM inputs; no inferred negative fire observations."""
from datetime import datetime, timedelta, timezone

import numpy as np

SHAPE = (30, 142, 200, 8)
CONTENT_TYPE = "application/vnd.firefusion.convlstm-f32"
FEATURES = (
    "era5land_temperature_2m_c",
    "era5_dewpoint_temperature_2m_c",
    "era5_total_precipitation",
    "era5_u_component_of_wind_10m",
    "era5_v_component_of_wind_10m",
    "era5land_surface_solar_radiation_downwards",
    "era5land_skin_temperature_c",
    "is_burning",
)
BYTES = int(np.prod(SHAPE)) * 4


def utc(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("An explicit timezone is required for verified input")
    return value.astimezone(timezone.utc)


def expected_window(now):
    now = utc(now)
    # Allow one hour for the completed 12-hour bucket to become available.
    cutoff = now - timedelta(hours=1)
    end = cutoff.replace(hour=(cutoff.hour // 12) * 12, minute=0, second=0, microsecond=0)
    return end - timedelta(hours=12 * 29), end


def validate_window(end, now):
    if utc(end) != expected_window(now)[1]:
        raise ValueError("Forecast source is not for the expected 12-hour window")


def checked_array(values):
    array = np.asarray(values, dtype="<f4")
    if array.shape != SHAPE or not np.isfinite(array).all():
        raise ValueError("Invalid ConvLSTM input shape or non-finite values")
    if not np.isin(array[..., 7], (0, 1)).all():
        raise ValueError("Fire labels must be explicitly 0 or 1")
    return array


def encode(values):
    return checked_array(values).tobytes(order="C")


def decode(body):
    if len(body) != BYTES:
        raise ValueError("Invalid ConvLSTM message length")
    return checked_array(np.frombuffer(body, dtype="<f4").reshape(SHAPE))


def assemble(rows, start, end, lats, lons):
    """Rows must come from the agreed, provenance-verified source view.

    Each row contains timestamp, row, column, SW latitude/longitude and
    eight raw features. Missing rows are not silently imputed.
    """
    start, end = utc(start), utc(end)
    if end - start != timedelta(hours=12 * (SHAPE[0] - 1)):
        raise ValueError("Invalid source window")
    lats, lons = np.asarray(lats), np.asarray(lons)
    if lats.shape != (SHAPE[1],) or lons.shape != (SHAPE[2],):
        raise ValueError("Invalid grid axes")
    values = np.empty(SHAPE, dtype="<f4")
    seen = np.zeros(SHAPE[:-1], dtype=bool)
    for stamp, row, col, lat, lon, *features in rows:
        delta = utc(stamp) - start
        t, remainder = divmod(delta, timedelta(hours=12))
        if remainder or not (0 <= t < SHAPE[0] and 0 <= row < SHAPE[1] and 0 <= col < SHAPE[2]):
            raise ValueError("Observation outside canonical window or grid")
        if not np.isclose(lat, lats[row], rtol=0, atol=1e-5) or not np.isclose(lon, lons[col], rtol=0, atol=1e-5):
            raise ValueError("Observation does not match canonical grid axes")
        if seen[t, row, col]:
            raise ValueError("Duplicate observation")
        if len(features) != 8 or any(v is None for v in features) or features[-1] not in (0, 1):
            raise ValueError("Missing or invalid source feature")
        values[t, row, col] = features
        seen[t, row, col] = True
    if not seen.all():
        raise ValueError("Incomplete verified forecast window")
    return checked_array(values)
