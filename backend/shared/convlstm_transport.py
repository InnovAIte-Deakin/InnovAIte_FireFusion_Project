"""Raw, unscaled ConvLSTM inputs; no inferred negative fire observations."""
from datetime import datetime, timedelta, timezone

import numpy as np
from bisect import bisect_right, bisect_left
from math import isfinite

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
    # Training timestamps are interval starts. Select the last fully
    # elapsed 12-hour interval, not the interval that has just started.
    end = cutoff.replace(hour=(cutoff.hour // 12) * 12, minute=0, second=0, microsecond=0) - timedelta(hours=12)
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


def assemble_verified_source(coverage, detections, weather, start, end, lats, lons):
    """Map raw FIRMS detections; confirmed coverage alone permits zero labels."""
    start, end = utc(start), utc(end)
    times = [start + timedelta(hours=12 * i) for i in range(SHAPE[0])]
    if end != times[-1] or len(coverage) != len(times) or {utc(t) for t in coverage} != set(times):
        raise ValueError("Incomplete or duplicate verified FIRMS coverage")
    lats, lons = list(lats), list(lons)
    for axis, size in ((lats, SHAPE[1]), (lons, SHAPE[2])):
        if len(axis) != size or any(not isfinite(v) for v in axis) or any(b <= a for a,b in zip(axis, axis[1:])):
            raise ValueError("Invalid model grid axes")
    slots = {t:i for i,t in enumerate(times)}
    fire = np.zeros(SHAPE[:-1], dtype=bool)
    def detection_index(axis, value):
        if value is None or not isfinite(value):
            raise ValueError("Invalid detection coordinate")
        outer_edge = axis[-1] + (axis[-1] - axis[-2])
        if value < axis[0] or value >= outer_edge:
            return None
        return bisect_right(axis, value) - 1
    for stamp, lat, lon in detections:
        t = slots.get(utc(stamp))
        if t is None:
            raise ValueError("Detection outside verified bucket")
        r, c = detection_index(lats, lat), detection_index(lons, lon)
        if r is not None and c is not None:
            fire[t,r,c] = True
    def weather_index(axis, value):
        if value is None or not isfinite(value):
            raise ValueError("Invalid weather coordinate")
        # Weather must be from the canonical SW grid, not a snapped FIRMS centre.
        idx = bisect_left(axis, value)
        for i in (idx, idx-1):
            if 0 <= i < len(axis) and abs(axis[i] - value) <= 1e-5:
                return i
        raise ValueError("Weather coordinate is not on the model grid (canonical coordinate required)")
    values = np.empty(SHAPE, dtype="<f4")
    seen = np.zeros(SHAPE[:-1], dtype=bool)
    for stamp, lat, lon, *features in weather:
        t = slots.get(utc(stamp))
        r, c = weather_index(lats, lat), weather_index(lons, lon)
        if t is None or seen[t,r,c] or len(features) != 7 or any(v is None for v in features):
            raise ValueError("Missing, duplicate or misaligned weather observation")
        values[t,r,c,:7] = features
        seen[t,r,c] = True
    if not seen.all():
        raise ValueError("Incomplete weather grid")
    values[...,7] = fire
    return checked_array(values)
