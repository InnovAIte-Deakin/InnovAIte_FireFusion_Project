#!/bin/bash

DOWNLOADS="$HOME/Downloads"
ARCHIVES="$DOWNLOADS"
OUTPUT_DIR="$DOWNLOADS/firefusion_convlstm_weather_parts"
FINAL="$DOWNLOADS/firefusion_convlstm_weather_2018_2022.csv"

mkdir -p "$OUTPUT_DIR"

TEMP_DIR=$(mktemp -d)
trap 'rm -rf "$TEMP_DIR"' EXIT

for YEAR in 2018 2019 2020 2021 2022; do

    ERA5="$DOWNLOADS/FireFusion_ERA5_Victoria_12Hourly_5kmGrid_${YEAR}.csv"
    ZIP="$ARCHIVES/ERA5_Land_${YEAR}.zip"

    if [ ! -s "$ERA5" ] || [ ! -s "$ZIP" ]; then
        echo "ERROR: Missing ERA5 CSV or ERA5-Land archive for $YEAR"
        exit 1
    fi

    for HALF in Jan_Jun Jul_Dec; do

        HALF_NAME=$(echo "$HALF" | tr '[:upper:]' '[:lower:]')
        OUTPUT="$OUTPUT_DIR/firefusion_convlstm_weather_${YEAR}_${HALF_NAME}.csv"

        MEMBER="FireFusion_ERA5_Land_Victoria_${YEAR}_${HALF}_12Hourly_5kmGrid.csv"

        if [ -s "$OUTPUT" ]; then
            echo "SKIPPING existing output: $OUTPUT"
            continue
        fi

        echo ""
        echo "=========================================="
        echo "PROCESSING $YEAR $HALF"
        echo "=========================================="

        ERA5LAND="$TEMP_DIR/era5land_${YEAR}_${HALF}.csv"

        # Reuse an already extracted source file if available.
        EXISTING=$(find "$DOWNLOADS/FireFusion_ConvLSTM_Merged_2018_2022" \
            -type f -name "$MEMBER" -print -quit 2>/dev/null)

        if [ -n "$EXISTING" ]; then
            ERA5LAND="$EXISTING"
            echo "Using extracted ERA5-Land file."
        else
            echo "Extracting $MEMBER ..."
            unzip -p "$ZIP" "$MEMBER" > "$ERA5LAND"

            if [ $? -ne 0 ] || [ ! -s "$ERA5LAND" ]; then
                echo "ERROR: Could not extract $MEMBER"
                exit 1
            fi
        fi

        python3 backend/utilities/data-engineering/prepare_convlstm_weather.py \
            --era5 "$ERA5" \
            --era5land "$ERA5LAND" \
            --output "$OUTPUT"

        if [ $? -ne 0 ] || [ ! -s "$OUTPUT" ]; then
            echo "ERROR: Merge failed for $YEAR $HALF"
            exit 1
        fi

        echo "Completed: $OUTPUT"

        # Remove only the temporary extracted archive member.
        if [ "$ERA5LAND" = "$TEMP_DIR/era5land_${YEAR}_${HALF}.csv" ]; then
            rm -f "$ERA5LAND"
        fi

    done
done

echo ""
echo "=========================================="
echo "COMBINING ALL TEN PERIODS"
echo "=========================================="

python3 - "$OUTPUT_DIR" "$FINAL" <<'PY'
import csv
import glob
import os
import sys

folder, destination = sys.argv[1:3]
files = sorted(glob.glob(os.path.join(folder, "*.csv")))

if len(files) != 10:
    raise SystemExit(
        f"Expected 10 period files, found {len(files)}. "
        "Check the individual merge outputs."
    )

total = 0

with open(destination, "w", newline="") as output:
    writer = None

    for path in files:
        print(f"Combining {os.path.basename(path)}")

        with open(path, newline="") as source:
            reader = csv.reader(source)
            header = next(reader)

            if writer is None:
                writer = csv.writer(output)
                writer.writerow(header)

            elif header != writer_header:
                raise SystemExit(f"Column mismatch in {path}")

            for row in reader:
                writer.writerow(row)
                total += 1

                if total % 1_000_000 == 0:
                    print(f"Combined {total:,} records")

        if writer is not None and 'writer_header' not in globals():
            writer_header = header

print("\n========== FINAL DATASET ==========")
print(f"Output: {destination}")
print(f"Records: {total:,}")
print(f"Period files: {len(files)}")
PY

if [ $? -ne 0 ]; then
    echo "ERROR: Final combination failed."
    exit 1
fi

echo ""
echo "ALL PROCESSING COMPLETED."
