#!/usr/bin/env python3

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile
import duckdb


FEATURES = {
    "era5land_temperature_2m_c": ("land", "temperature_2m_c"),
    "era5_dewpoint_temperature_2m_c": ("era5", "dewpoint_temperature_2m_c"),
    "era5_total_precipitation": ("era5", "total_precipitation"),
    "era5_u_component_of_wind_10m": ("era5", "u_component_of_wind_10m"),
    "era5_v_component_of_wind_10m": ("era5", "v_component_of_wind_10m"),
    "era5land_surface_solar_radiation_downwards": (
        "land", "surface_solar_radiation_downwards"
    ),
    "era5land_skin_temperature_c": ("land", "skin_temperature_c"),
}

SHARED = {
    "datetime", ".geo", "timestamp", "interval_start", "interval_end"
}


def quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def identifier(value):
    return '"' + value.replace('"', '""') + '"'


def extract_land_files(zip_path, work_dir):
    work_dir.mkdir(parents=True, exist_ok=True)
    extracted = []

    with ZipFile(zip_path) as archive:
        members = [
            item for item in archive.infolist()
            if item.filename.lower().endswith(".csv")
            and not item.filename.startswith("__MACOSX/")
        ]

        if len(members) != 2:
            raise RuntimeError(
                f"Expected 2 ERA5-Land CSV files, found {len(members)}"
            )

        for member in members:
            name = Path(member.filename).name
            destination = work_dir / name

            if not destination.exists() or destination.stat().st_size != member.file_size:
                print(f"Extracting {name} ...")
                with archive.open(member) as source, destination.open("wb") as target:
                    while True:
                        chunk = source.read(8 * 1024 * 1024)
                        if not chunk:
                            break
                        target.write(chunk)
            else:
                print(f"Using existing extraction: {name}")

            extracted.append(destination)

    return sorted(extracted)



def canonical_geometry_id(value):
    if value is None:
        raise ValueError("Missing .geo value")

    geometry = json.loads(str(value))
    canonical = json.dumps(
        geometry,
        sort_keys=True,
        separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--era5-dir", type=Path, required=True)
    parser.add_argument("--era5-land-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    year = args.year
    era5_path = (
        args.era5_dir /
        f"FireFusion_ERA5_Victoria_12Hourly_5kmGrid_{year}.csv"
    )
    zip_path = args.era5_land_dir / f"ERA5_Land_{year}.zip"

    if not era5_path.is_file():
        raise FileNotFoundError(era5_path)
    if not zip_path.is_file():
        raise FileNotFoundError(zip_path)

    work_dir = args.output_dir / f"work_{year}"
    temp_dir = args.output_dir / f"duckdb_temp_{year}"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    temp_dir.mkdir(parents=True, exist_ok=True)

    land_files = extract_land_files(zip_path, work_dir)

    db_path = args.output_dir / f"validation_{year}.duckdb"
    con = duckdb.connect(str(db_path))
    con.execute("SET memory_limit = '8GB'")
    con.execute("SET threads = 4")
    con.execute(f"SET temp_directory = {quote(temp_dir)}")
    con.execute("SET preserve_insertion_order = false")

    con.create_function(
        "canonical_geometry_id",
        canonical_geometry_id,
        ["VARCHAR"],
        "VARCHAR"
    )


    try:
        land_list = "[" + ", ".join(quote(p) for p in land_files) + "]"

        con.execute(f"""
            CREATE OR REPLACE VIEW era5 AS
            SELECT * FROM read_csv_auto(
                {quote(era5_path)},
                all_varchar = true
            )
        """)

        con.execute(f"""
            CREATE OR REPLACE VIEW land AS
            SELECT * FROM read_csv_auto(
                {land_list},
                all_varchar = true,
                union_by_name = true
            )
        """)

        print("\n========== INPUT ROW COUNTS ==========")
        era5_count = con.execute("SELECT COUNT(*) FROM era5").fetchone()[0]
        land_count = con.execute("SELECT COUNT(*) FROM land").fetchone()[0]
        print("ERA5 rows:", era5_count)
        print("ERA5-Land rows:", land_count)

        print("\n========== REQUIRED COLUMN CHECK ==========")
        era5_cols = {
            row[0] for row in con.execute("DESCRIBE era5").fetchall()
        }
        land_cols = {
            row[0] for row in con.execute("DESCRIBE land").fetchall()
        }

        required_era5 = {
            "datetime", ".geo", "timestamp", "interval_start",
            "interval_end", "dewpoint_temperature_2m_c",
            "total_precipitation", "u_component_of_wind_10m",
            "v_component_of_wind_10m"
        }
        required_land = {
            "datetime", ".geo", "timestamp", "interval_start",
            "interval_end", "temperature_2m_c",
            "surface_solar_radiation_downwards", "skin_temperature_c"
        }

        missing_era5 = required_era5 - era5_cols
        missing_land = required_land - land_cols

        if missing_era5 or missing_land:
            raise RuntimeError(
                f"Missing ERA5 columns: {sorted(missing_era5)}; "
                f"missing ERA5-Land columns: {sorted(missing_land)}"
            )

        print("All required columns are present.")

        print("\n========== DATETIME VALIDATION ==========")
        for name in ("era5", "land"):
            invalid = con.execute(f"""
                SELECT COUNT(*) FROM {name}
                WHERE TRY_CAST(datetime AS TIMESTAMP) IS NULL
                   OR EXTRACT(YEAR FROM TRY_CAST(datetime AS TIMESTAMP)) != {year}
            """).fetchone()[0]
            print(f"{name}: invalid or wrong-year datetime rows = {invalid}")
            if invalid:
                raise RuntimeError(f"{name} contains invalid or wrong-year dates")

        print("\n========== DUPLICATE KEY VALIDATION ==========")
        for name in ("era5", "land"):
            duplicates = con.execute(f"""
                SELECT COUNT(*) FROM (
                    SELECT datetime, ".geo"
                    FROM {name}
                    GROUP BY datetime, ".geo"
                    HAVING COUNT(*) > 1
                )
            """).fetchone()[0]
            print(f"{name}: duplicate datetime/.geo groups = {duplicates}")
            if duplicates:
                raise RuntimeError(f"{name} contains duplicate join keys")

        print("\n========== KEY COVERAGE VALIDATION ==========")
        era5_only = con.execute("""
            SELECT COUNT(*) FROM era5 e
            WHERE NOT EXISTS (
                SELECT 1 FROM land l
                WHERE l.datetime = e.datetime AND l.".geo" = e.".geo"
            )
        """).fetchone()[0]

        land_only = con.execute("""
            SELECT COUNT(*) FROM land l
            WHERE NOT EXISTS (
                SELECT 1 FROM era5 e
                WHERE e.datetime = l.datetime AND e.".geo" = l.".geo"
            )
        """).fetchone()[0]

        print("ERA5 keys missing from ERA5-Land:", era5_only)
        print("ERA5-Land keys missing from ERA5:", land_only)

        if era5_only or land_only or era5_count != land_count:
            raise RuntimeError("The datasets do not have identical key coverage")

        print("\n========== SHARED METADATA VALIDATION ==========")
        metadata_mismatches = con.execute("""
            SELECT COUNT(*)
            FROM era5 e
            JOIN land l
              ON e.datetime = l.datetime AND e.".geo" = l.".geo"
            WHERE e.timestamp IS DISTINCT FROM l.timestamp
               OR e.interval_start IS DISTINCT FROM l.interval_start
               OR e.interval_end IS DISTINCT FROM l.interval_end
        """).fetchone()[0]

        print("Shared metadata mismatches:", metadata_mismatches)
        if metadata_mismatches:
            raise RuntimeError("Shared metadata differs between datasets")

        print("\n========== CONVLSTM FEATURE VALIDATION ==========")
        for output_name, (source, column) in FEATURES.items():
            invalid = con.execute(f"""
                SELECT COUNT(*) FROM {source}
                WHERE TRY_CAST({identifier(column)} AS DOUBLE) IS NULL
            """).fetchone()[0]

            print(f"{output_name}: invalid/null values = {invalid}")
            if invalid:
                raise RuntimeError(
                    f"Feature {output_name} has {invalid} invalid/null values"
                )

        print("\n========== BUILD OUTPUT ==========")

        projections = [
            'canonical_geometry_id(e.".geo") AS geometry_id',
            'e.datetime AS datetime',
            'e.".geo" AS ".geo"',
            'e.timestamp AS timestamp',
            'e.interval_start AS interval_start',
            'e.interval_end AS interval_end',
        ]

        era5_feature_columns = {
            column for source_name, column in FEATURES.values()
            if source_name == "era5"
        }

        for column in sorted(era5_cols - SHARED):
            if column in era5_feature_columns:
                continue
            projections.append(
                f'e.{identifier(column)} AS {identifier("era5_" + column)}'
            )

        land_feature_columns = {
            column for source_name, column in FEATURES.values()
            if source_name == "land"
        }

        for column in sorted(land_cols - SHARED):
            if column in land_feature_columns:
                continue
            projections.append(
                f'l.{identifier(column)} AS {identifier("era5land_" + column)}'
            )

        for output_name, (source, column) in FEATURES.items():
            alias = identifier(output_name)
            table_alias = "e" if source == "era5" else "l"
            projections.append(
                f'TRY_CAST({table_alias}.{identifier(column)} AS DOUBLE) '
                f'AS {alias}'
            )

        output = (
            args.output_dir /
            f"FireFusion_ERA5_ERA5Land_Victoria_12Hourly_5kmGrid_{year}.csv"
        )
        partial = output.with_suffix(".csv.partial")

        if partial.exists():
            partial.unlink()

        query = f"""
            SELECT {", ".join(projections)}
            FROM era5 e
            INNER JOIN land l
              ON e.datetime = l.datetime AND e.".geo" = l.".geo"
        """

        con.execute(f"""
            COPY ({query})
            TO {quote(partial)}
            (FORMAT CSV, HEADER, DELIMITER ',')
        """)

        written = con.execute(f"""
            SELECT COUNT(*) FROM read_csv_auto(
                {quote(partial)}, all_varchar = true
            )
        """).fetchone()[0]

        if written != era5_count:
            raise RuntimeError(
                f"Output row count {written} does not match inputs {era5_count}"
            )

        partial.replace(output)

        print("\n========== SUCCESS ==========")
        print("Output:", output)
        print("Rows:", written)
        print("Size GiB:", round(output.stat().st_size / (1024**3), 3))

    finally:
        con.close()


if __name__ == "__main__":
    main()
