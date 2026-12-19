import csv
import json
import os
import shutil
import numpy as np

SOURCE = os.path.expanduser(
    "~/Downloads/firefusion_convlstm_weather_2018_2022.csv"
)
MAPPING = os.path.expanduser(
    "~/Downloads/firefusion_convlstm_grid_mapping.json"
)
AXES = "ai-modelling/src/models/bushfire/checkpoints/convlstm_grid_axes.npz"

OUTPUT = os.path.expanduser(
    "~/Downloads/firefusion_convlstm_weather_grid.npy"
)
TIMES_OUTPUT = os.path.expanduser(
    "~/Downloads/firefusion_convlstm_weather_timestamps.json"
)

FEATURES = [
    "era5land_temperature_2m_c",
    "era5_dewpoint_temperature_2m_c",
    "era5_total_precipitation",
    "era5_u_component_of_wind_10m",
    "era5_v_component_of_wind_10m",
    "era5land_surface_solar_radiation_downwards",
    "era5land_skin_temperature_c",
]

with open(MAPPING) as f:
    mapping = json.load(f)

axes = np.load(AXES)
height = len(axes["lats"])
width = len(axes["lons"])

# The merged CSV is chronologically sorted, so timestamps can
# be indexed as they are encountered.
timestamps = []
time_lookup = {}

shape = None
grid = None

matched = 0
unmapped = 0
invalid = 0
previous_datetime = None

required_free = 4 * 1024**3
free = shutil.disk_usage(os.path.dirname(OUTPUT)).free

if free < required_free:
    raise SystemExit(
        f"Insufficient disk space. Need at least 4 GB free; "
        f"currently {free / 1024**3:.2f} GB."
    )

with open(SOURCE, newline="") as f:
    reader = csv.DictReader(f)

    missing = set(["datetime", "grid_id"] + FEATURES) - set(reader.fieldnames)
    if missing:
        raise SystemExit(f"Missing CSV columns: {missing}")

    for row in reader:
        dt = row["datetime"]

        if dt not in time_lookup:
            if previous_datetime is not None and dt < previous_datetime:
                raise SystemExit("Input timestamps are not chronological.")

            time_lookup[dt] = len(timestamps)
            timestamps.append(dt)
            previous_datetime = dt

        position = mapping.get(row["grid_id"])

        if position is None:
            unmapped += 1
            continue

        r, c = position

        if not (0 <= r < height and 0 <= c < width):
            invalid += 1
            continue

        try:
            values = np.array(
                [float(row[name]) for name in FEATURES],
                dtype=np.float32
            )

            if not np.isfinite(values).all():
                invalid += 1
                continue

            if grid is None:
                shape = (len(timestamps), height, width, len(FEATURES))
                grid = np.lib.format.open_memmap(
                    OUTPUT,
                    mode="w+",
                    dtype=np.float32,
                    shape=(3372, height, width, len(FEATURES))
                )
                grid[:] = np.nan

            grid[time_lookup[dt], r, c, :] = values
            matched += 1

        except (ValueError, TypeError, KeyError):
            invalid += 1

        if matched and matched % 1_000_000 == 0:
            print(f"Placed {matched:,} weather records")

if grid is None:
    raise SystemExit("No weather records were placed.")

grid.flush()

# Trim the array if the actual number of timestamps differs.
if len(timestamps) != 3372:
    raise SystemExit(
        f"Expected 3372 timestamps, found {len(timestamps)}. "
        "Tensor has not been accepted."
    )

with open(TIMES_OUTPUT, "w") as f:
    json.dump(timestamps, f)

print("\n========== WEATHER GRID SUMMARY ==========")
print("Tensor:", OUTPUT)
print("Shape:", grid.shape)
print("Timestamps:", len(timestamps))
print("Mapped records:", f"{matched:,}")
print("Unmapped records:", f"{unmapped:,}")
print("Invalid records:", f"{invalid:,}")

valid_cells = np.any(np.isfinite(grid), axis=(0, 3))
print("Cells containing weather:", int(valid_cells.sum()))
print("Expected cells:", height * width)
print("Missing cells:", int((~valid_cells).sum()))
