import os
from io import StringIO
from datetime import datetime, timezone

import pandas as pd
import requests
from dotenv import load_dotenv
from sqlalchemy import text

from db_connection import get_db_engine
from transform_firms import parse_confidence, parse_utc_time


# Bounding boxes use: west,south,east,north
AUSTRALIA_BBOX = "112.0,-44.0,154.0,-10.0"
VICTORIA_BBOX = "140.9,-39.2,150.0,-33.9"

DEFAULT_SOURCE = "VIIRS_SNPP_NRT"
DEFAULT_DAY_RANGE = 1

BASE_URL = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS "Fire_Events" (
    event_id INTEGER PRIMARY KEY,
    weather_id INTEGER NULL,
    topo_id INTEGER NULL,
    fuel_id INTEGER NULL,
    facility_id INTEGER NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    event_date DATE NOT NULL,
    event_time_utc TIMESTAMPTZ NULL,
    confidence_score INTEGER,
    confidence_rating VARCHAR(20) NULL,
    source_system VARCHAR(100) NOT NULL
);
"""

# Add the new columns to tables created before they existed.
ADD_COLUMNS_SQL = [
    'ALTER TABLE "Fire_Events" ADD COLUMN IF NOT EXISTS event_time_utc TIMESTAMPTZ NULL;',
    'ALTER TABLE "Fire_Events" ADD COLUMN IF NOT EXISTS confidence_rating VARCHAR(20) NULL;'
]

# One row per detection, shared with load_to_postgres.py. event_time_utc is
# part of the key so two detections at the same spot, day and confidence but
# different UTC times are both kept. Replaces uq_fire_events_realtime, which
# had no time and silently dropped the later detection.
# NULLS NOT DISTINCT needs PostgreSQL 15+ (Supabase default).
DROP_OLD_UNIQUE_INDEX_SQL = 'DROP INDEX IF EXISTS uq_fire_events_realtime;'

CREATE_UNIQUE_INDEX_SQL = """
CREATE UNIQUE INDEX IF NOT EXISTS uq_fire_events_detection
ON "Fire_Events" (latitude, longitude, event_date, event_time_utc, confidence_score, source_system)
NULLS NOT DISTINCT;
"""


CREATE_PERFORMANCE_INDEXES_SQL = [
    'CREATE INDEX IF NOT EXISTS idx_fire_events_latitude ON "Fire_Events" (latitude);',
    'CREATE INDEX IF NOT EXISTS idx_fire_events_longitude ON "Fire_Events" (longitude);',
    'CREATE INDEX IF NOT EXISTS idx_fire_events_event_date ON "Fire_Events" (event_date);',
    'CREATE INDEX IF NOT EXISTS idx_fire_events_location_date ON "Fire_Events" (latitude, longitude, event_date);'
]


def fetch_firms_live_data(
    area_coordinates: str = VICTORIA_BBOX,
    source: str = DEFAULT_SOURCE,
    day_range: int = DEFAULT_DAY_RANGE
) -> pd.DataFrame:
    load_dotenv()

    map_key = os.getenv("FIRMS_MAP_KEY")

    if not map_key:
        raise ValueError("FIRMS_MAP_KEY is missing. Please add it to your .env file.")

    if day_range < 1 or day_range > 5:
        raise ValueError("NASA FIRMS day_range must be between 1 and 5.")

    url = f"{BASE_URL}/{map_key}/{source}/{area_coordinates}/{day_range}"

    print(f"Fetching live FIRMS data from source: {source}")
    print(f"Area: {area_coordinates}")
    print(f"Day range: {day_range}")

    response = requests.get(url, timeout=60)
    response.raise_for_status()

    if not response.text.strip():
        print("No data returned from NASA FIRMS.")
        return pd.DataFrame()

    df = pd.read_csv(StringIO(response.text))

    print(f"Rows fetched from FIRMS: {len(df)}")

    return df


def transform_live_firms_data(
    df: pd.DataFrame,
    source: str = DEFAULT_SOURCE
) -> pd.DataFrame:
    output_columns = [
        "weather_id",
        "topo_id",
        "fuel_id",
        "facility_id",
        "latitude",
        "longitude",
        "event_date",
        "event_time_utc",
        "confidence_score",
        "confidence_rating",
        "source_system"
    ]

    if df.empty:
        return pd.DataFrame(columns=output_columns)

    required_columns = ["latitude", "longitude", "acq_date", "confidence"]
    missing_columns = [col for col in required_columns if col not in df.columns]

    if missing_columns:
        raise ValueError(f"Missing required FIRMS columns: {missing_columns}")

    df = df.copy()

    df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
    acq_date = pd.to_datetime(df["acq_date"], errors="coerce")
    df["event_date"] = acq_date.dt.date

    # Same validation as the historical pipeline: letters are mapped to a
    # score, and inf / out-of-range values become NaN instead of crashing.
    df["confidence_score"] = parse_confidence(df["confidence"]).round()
    df["confidence_rating"] = df["confidence"].astype(str).str.strip()

    # Malformed acq_time (345.5, 2575, inf) leaves the time blank.
    if "acq_time" in df.columns:
        df["event_time_utc"] = parse_utc_time(acq_date, df["acq_time"])
    else:
        df["event_time_utc"] = pd.NaT

    df = df.reset_index(drop=True)
    fire_df = pd.DataFrame(index=df.index)

    fire_df["weather_id"] = pd.Series([None] * len(df), dtype="Int64")
    fire_df["topo_id"] = pd.Series([None] * len(df), dtype="Int64")
    fire_df["fuel_id"] = pd.Series([None] * len(df), dtype="Int64")
    fire_df["facility_id"] = pd.Series([None] * len(df), dtype="Int64")

    fire_df["latitude"] = df["latitude"]
    fire_df["longitude"] = df["longitude"]
    fire_df["event_date"] = df["event_date"]
    fire_df["event_time_utc"] = df["event_time_utc"]
    fire_df["confidence_rating"] = df["confidence_rating"]
    fire_df["confidence_score"] = pd.to_numeric(
        df["confidence_score"],
        errors="coerce"
    ).astype("Int64")

    fire_df["source_system"] = f"NASA FIRMS {source}"

    fire_df = fire_df.dropna(
        subset=["latitude", "longitude", "event_date", "confidence_score"]
    )

    fire_df = fire_df[output_columns]

    # Remove exact repeats inside the API response before loading. UTC time
    # is part of the key so separate satellite passes are both kept.
    fire_df = fire_df.drop_duplicates(
        subset=[
            "latitude",
            "longitude",
            "event_date",
            "event_time_utc",
            "confidence_score",
            "source_system"
        ]
    )

    print(f"Rows after transformation: {len(fire_df)}")

    return fire_df


def insert_live_fire_events(fire_df: pd.DataFrame) -> None:
    if fire_df.empty:
        print("No records to insert.")
        return

    engine = get_db_engine()

    with engine.begin() as connection:
        connection.execute(text(CREATE_TABLE_SQL))

        for add_column_sql in ADD_COLUMNS_SQL:
            connection.execute(text(add_column_sql))

        connection.execute(text(DROP_OLD_UNIQUE_INDEX_SQL))

        # Remove duplicate records already in the table so the unique index can be created.
        deduplicate_sql = """
        DELETE FROM "Fire_Events" a
        USING "Fire_Events" b
        WHERE a.event_id > b.event_id
        AND a.latitude = b.latitude
        AND a.longitude = b.longitude
        AND a.event_date = b.event_date
        AND a.event_time_utc IS NOT DISTINCT FROM b.event_time_utc
        AND a.confidence_score IS NOT DISTINCT FROM b.confidence_score
        AND a.source_system = b.source_system;
        """

        connection.execute(text(deduplicate_sql))

        connection.execute(text(CREATE_UNIQUE_INDEX_SQL))

        for index_sql in CREATE_PERFORMANCE_INDEXES_SQL:
            connection.execute(text(index_sql))

        staging_table = "fire_events_staging"

        fire_df.to_sql(
            staging_table,
            con=connection,
            if_exists="replace",
            index=False,
            method="multi"
        )

        insert_sql = """
        INSERT INTO "Fire_Events" (
            event_id,
            weather_id,
            topo_id,
            fuel_id,
            facility_id,
            latitude,
            longitude,
            event_date,
            event_time_utc,
            confidence_score,
            confidence_rating,
            source_system
        )
        SELECT
            (
                SELECT COALESCE(MAX(event_id), 0)
                FROM "Fire_Events"
            ) + ROW_NUMBER() OVER () AS event_id,
            NULL::INTEGER AS weather_id,
            NULL::INTEGER AS topo_id,
            NULL::INTEGER AS fuel_id,
            NULL::INTEGER AS facility_id,
            latitude,
            longitude,
            event_date,
            event_time_utc,
            confidence_score,
            confidence_rating,
            source_system
        FROM fire_events_staging
        ON CONFLICT (
            latitude,
            longitude,
            event_date,
            event_time_utc,
            confidence_score,
            source_system
        )
        DO NOTHING;
        """

        connection.execute(text(insert_sql))
        connection.execute(text("DROP TABLE IF EXISTS fire_events_staging;"))

    print("Live FIRMS data inserted into PostgreSQL successfully.")


def run_realtime_ingestion(
    area_coordinates: str = VICTORIA_BBOX,
    source: str = DEFAULT_SOURCE,
    day_range: int = DEFAULT_DAY_RANGE
) -> None:
    print("=" * 60)
    print("Starting NASA FIRMS real-time ingestion")
    print(f"Run time UTC: {datetime.now(timezone.utc)}")
    print("=" * 60)

    raw_df = fetch_firms_live_data(
        area_coordinates=area_coordinates,
        source=source,
        day_range=day_range
    )

    fire_df = transform_live_firms_data(
        raw_df,
        source=source
    )

    insert_live_fire_events(fire_df)

    print("=" * 60)
    print("NASA FIRMS real-time ingestion completed")
    print("=" * 60)


if __name__ == "__main__":
    run_realtime_ingestion(
        area_coordinates=VICTORIA_BBOX,
        source=DEFAULT_SOURCE,
        day_range=1
    )