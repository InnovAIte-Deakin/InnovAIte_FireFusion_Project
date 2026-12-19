import csv
import json
import os
import numpy as np

source = os.path.expanduser(
    "~/Downloads/FireFusion_ConvLSTM_Merged_2018_2022/work_2018/"
    "FireFusion_ERA5_Land_Victoria_2018_Jan_Jun_12Hourly_5kmGrid.csv"
)

axes_path = (
    "ai-modelling/src/models/bushfire/checkpoints/"
    "convlstm_grid_axes.npz"
)

output = os.path.expanduser(
    "~/Downloads/firefusion_convlstm_grid_mapping.json"
)

axes = np.load(axes_path)
lats = np.sort(axes["lats"])
lons = np.sort(axes["lons"])

mapping = {}
invalid = 0

with open(source, newline="") as f:
    reader = csv.DictReader(f)

    for row in reader:
        grid_id = row["grid_id"]

        if grid_id in mapping:
            continue

        try:
            geo = json.loads(row[".geo"])
            points = [
                point
                for ring in geo["coordinates"]
                for point in ring
            ]

            min_lon = min(p[0] for p in points)
            min_lat = min(p[1] for p in points)

            col = int(np.argmin(np.abs(lons - min_lon)))
            grid_row = int(np.argmin(np.abs(lats - min_lat)))

            lon_error = abs(lons[col] - min_lon)
            lat_error = abs(lats[grid_row] - min_lat)

            if lon_error > 0.001 or lat_error > 0.001:
                invalid += 1
                continue

            mapping[grid_id] = [grid_row, col]

        except Exception:
            invalid += 1

with open(output, "w") as f:
    json.dump(mapping, f)

print("========== GRID MAPPING ==========")
print("Grid axes:", len(lats), "x", len(lons))
print("Expected cells:", len(lats) * len(lons))
print("Mapped grid IDs:", len(mapping))
print("Invalid mappings:", invalid)
print("Mapping output:", output)

rows = {v[0] for v in mapping.values()}
cols = {v[1] for v in mapping.values()}

print("Rows represented:", len(rows))
print("Columns represented:", len(cols))
