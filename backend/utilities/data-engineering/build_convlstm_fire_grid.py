import csv
import json
import os
from datetime import datetime, timedelta
import numpy as np

SATELLITE = os.path.expanduser(
    "~/Downloads/satellite_detections_within_fires.csv"
)

TIMESTAMPS = os.path.expanduser(
    "~/Downloads/firefusion_convlstm_weather_timestamps.json"
)

AXES = "ai-modelling/src/models/bushfire/checkpoints/convlstm_grid_axes.npz"

OUTPUT = os.path.expanduser(
    "~/Downloads/firefusion_convlstm_fire_grid.npy"
)

with open(TIMESTAMPS) as f:
    timestamps = json.load(f)

time_lookup = {
    datetime.strptime(t, "%Y-%m-%d %H:%M"): i
    for i, t in enumerate(timestamps)
}

axes = np.load(AXES)
height = len(axes["lats"])
width = len(axes["lons"])

shape = (len(timestamps), height, width, 1)

grid = np.lib.format.open_memmap(
    OUTPUT,
    mode="w+",
    dtype=np.float32,
    shape=shape
)

grid[:] = 0.0

placed = 0
outside_time = 0
outside_grid = 0
invalid = 0

with open(SATELLITE, newline="") as f:
    reader = csv.DictReader(f)

    required = {"datetime", "daynight", "cell_x", "cell_y"}
    missing = required - set(reader.fieldnames)

    if missing:
        raise SystemExit(f"Missing satellite columns: {missing}")

    for record in reader:
        try:
            date = datetime.fromisoformat(record["datetime"])
            satellite_time = date + timedelta(
                hours=int(record["daynight"]) * 12
            )

            t = time_lookup.get(satellite_time)

            if t is None:
                outside_time += 1
                continue

            x = int(record["cell_x"])
            y = int(record["cell_y"])

            if not (0 <= x < width and 0 <= y < height):
                outside_grid += 1
                continue

            # Match the original training implementation:
            # every recorded satellite fire detection marks a positive cell.
            grid[t, y, x, 0] = 1.0
            placed += 1

        except (ValueError, TypeError, KeyError):
            invalid += 1

grid.flush()

print("\n========== FIRE GRID SUMMARY ==========")
print("Output:", OUTPUT)
print("Shape:", grid.shape)
print("Satellite records placed:", placed)
print("Outside weather time window:", outside_time)
print("Outside grid:", outside_grid)
print("Invalid records:", invalid)
print("Positive grid cells:", int(grid.sum()))
print("Unique positive time-cell combinations:", int(grid.sum()))
print("Negative grid cells:", int(grid.size - grid.sum()))
