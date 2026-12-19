#!/usr/bin/env python3

import argparse
import csv
import sys
from pathlib import Path

FEATURES = [
    "era5land_temperature_2m_c",
    "era5_dewpoint_temperature_2m_c",
    "era5_total_precipitation",
    "era5_u_component_of_wind_10m",
    "era5_v_component_of_wind_10m",
    "era5land_surface_solar_radiation_downwards",
    "era5land_skin_temperature_c",
]

def record_key(row):
    return row["datetime"], row["grid_id"]

def read_records(path):
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        required = {"datetime", "grid_id"}
        missing = required - set(reader.fieldnames or [])

        if missing:
            raise ValueError(f"{path.name}: missing columns {sorted(missing)}")

        for row in reader:
            yield row

def main():
    parser = argparse.ArgumentParser(
        description="Merge ERA5 and ERA5-Land into ConvLSTM weather features."
    )
    parser.add_argument("--era5", required=True, type=Path)
    parser.add_argument("--era5land", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    if not args.era5.is_file() or not args.era5land.is_file():
        sys.exit("ERROR: One or both input CSV files do not exist.")

    args.output.parent.mkdir(parents=True, exist_ok=True)

    era5_iter = iter(read_records(args.era5))
    land_iter = iter(read_records(args.era5land))

    era5 = next(era5_iter, None)
    land = next(land_iter, None)

    written = 0
    unmatched_era5 = 0
    unmatched_land = 0
    invalid = 0

    with args.output.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(
            output,
            fieldnames=["datetime", "grid_id"] + FEATURES
        )
        writer.writeheader()

        while era5 is not None and land is not None:
            key_era5 = record_key(era5)
            key_land = record_key(land)

            if key_era5 < key_land:
                unmatched_era5 += 1
                era5 = next(era5_iter, None)
                continue

            if key_land < key_era5:
                unmatched_land += 1
                land = next(land_iter, None)
                continue

            try:
                result = {
                    "datetime": era5["datetime"],
                    "grid_id": era5["grid_id"],
                    "era5land_temperature_2m_c": land["temperature_2m_c"],
                    "era5_dewpoint_temperature_2m_c": era5["dewpoint_temperature_2m_c"],
                    "era5_total_precipitation": era5["total_precipitation"],
                    "era5_u_component_of_wind_10m": land["u_component_of_wind_10m"],
                    "era5_v_component_of_wind_10m": land["v_component_of_wind_10m"],
                    "era5land_surface_solar_radiation_downwards": land["surface_solar_radiation_downwards"],
                    "era5land_skin_temperature_c": land["skin_temperature_c"],
                }

                values = [float(result[name]) for name in FEATURES]

                if not all(map(lambda value: value == value and abs(value) != float("inf"), values)):
                    raise ValueError("Non-finite weather value")

                writer.writerow(result)
                written += 1

            except (ValueError, TypeError, KeyError):
                invalid += 1

            era5 = next(era5_iter, None)
            land = next(land_iter, None)

            if written and written % 500000 == 0:
                print(f"Matched records written: {written:,}", flush=True)

        while era5 is not None:
            unmatched_era5 += 1
            era5 = next(era5_iter, None)

        while land is not None:
            unmatched_land += 1
            land = next(land_iter, None)

    print("\n========== MERGE SUMMARY ==========")
    print(f"Output: {args.output}")
    print(f"Matched records written: {written:,}")
    print(f"Invalid records skipped: {invalid:,}")
    print(f"Unmatched ERA5 records: {unmatched_era5:,}")
    print(f"Unmatched ERA5-Land records: {unmatched_land:,}")

    if written == 0:
        sys.exit("ERROR: No matching weather records. Check input ordering and keys.")

if __name__ == "__main__":
    main()
