"""
Shared storage rules for the "Fire_Events" table.

Both FIRMS loaders write to the same table:
- load_to_postgres.py (historical CSV), and
- realtime_ingest_firms.py (live API).

So both use the functions here. That way a historical reload never wipes
realtime rows, and loading in either order, or replaying the same data,
gives the same result.

What counts as one detection
----------------------------
A detection is identified by its location, date, UTC time, confidence and
source (the uq_fire_events_detection index). Two passes over the same spot
on the same day with different UTC times are two detections.

Reconciling older rows with no UTC time
---------------------------------------
Rows stored before event_time_utc existed have a blank time. When a
detection with a time arrives that matches such a row on location, date,
confidence and source, they are treated as the same observation:

1. The blank row gets the earliest matching incoming time filled in. It
   keeps its event_id, so anything that refers to it is unaffected.
2. Other incoming times for that spot and day are added as new detections.
3. A detection with a blank time is never added if that observation is
   already stored, with or without a time.
4. If a blank row is still left next to a row with a time for the same
   observation, the blank row is removed.

Running the same data again changes nothing.
"""

import pandas as pd
from sqlalchemy import text

TABLE = '"Fire_Events"'
STAGING = "fire_events_staging"

COLUMNS = [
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
    "source_system",
]

# Same observation, ignoring time. Used to match blank-time rows.
_SAME_OBSERVATION = """
    {a}.latitude = {b}.latitude
    AND {a}.longitude = {b}.longitude
    AND {a}.event_date = {b}.event_date
    AND {a}.confidence_score IS NOT DISTINCT FROM {b}.confidence_score
    AND {a}.source_system = {b}.source_system
"""


def _same(a, b):
    return _SAME_OBSERVATION.format(a=a, b=b)


CREATE_TABLE_SQL = f"""
CREATE TABLE IF NOT EXISTS {TABLE} (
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

# Columns added after the table was first created.
ADD_COLUMNS_SQL = [
    f"ALTER TABLE {TABLE} ADD COLUMN IF NOT EXISTS event_time_utc TIMESTAMPTZ NULL;",
    f"ALTER TABLE {TABLE} ADD COLUMN IF NOT EXISTS confidence_rating VARCHAR(20) NULL;",
]

# The old realtime index ignored time, so it dropped real second passes.
DROP_OLD_UNIQUE_INDEX_SQL = "DROP INDEX IF EXISTS uq_fire_events_realtime;"

# Remove exact repeats left by older runs, keeping the lowest event_id,
# so the unique index below can be created.
DEDUPE_EXISTING_SQL = f"""
DELETE FROM {TABLE} a
USING {TABLE} b
WHERE a.event_id > b.event_id
  AND {_same('a', 'b')}
  AND a.event_time_utc IS NOT DISTINCT FROM b.event_time_utc;
"""

# Rule 4: drop a blank-time row when the same observation has a time.
DROP_SUPERSEDED_BLANKS_SQL = f"""
DELETE FROM {TABLE} a
WHERE a.event_time_utc IS NULL
  AND EXISTS (
      SELECT 1 FROM {TABLE} b
      WHERE b.event_time_utc IS NOT NULL
        AND {_same('a', 'b')}
  );
"""

# NULLS NOT DISTINCT needs PostgreSQL 15+ (Supabase default).
CREATE_UNIQUE_INDEX_SQL = f"""
CREATE UNIQUE INDEX IF NOT EXISTS uq_fire_events_detection
ON {TABLE} (latitude, longitude, event_date, event_time_utc, confidence_score, source_system)
NULLS NOT DISTINCT;
"""

CREATE_INDEXES_SQL = [
    f"CREATE INDEX IF NOT EXISTS idx_fire_events_latitude ON {TABLE} (latitude);",
    f"CREATE INDEX IF NOT EXISTS idx_fire_events_longitude ON {TABLE} (longitude);",
    f"CREATE INDEX IF NOT EXISTS idx_fire_events_event_date ON {TABLE} (event_date);",
    f"CREATE INDEX IF NOT EXISTS idx_fire_events_location_date ON {TABLE} (latitude, longitude, event_date);",
]

# Rule 1: fill in the time on a stored blank row from the earliest matching
# incoming detection, unless a row with that time is already stored.
FILL_BLANK_TIMES_SQL = f"""
WITH incoming AS (
    SELECT latitude, longitude, event_date, confidence_score, source_system,
           MIN(event_time_utc) AS event_time_utc,
           MIN(confidence_rating) AS confidence_rating
    FROM {STAGING}
    WHERE event_time_utc IS NOT NULL
    GROUP BY latitude, longitude, event_date, confidence_score, source_system
)
UPDATE {TABLE} t
SET event_time_utc = s.event_time_utc,
    confidence_rating = COALESCE(t.confidence_rating, s.confidence_rating)
FROM incoming s
WHERE t.event_time_utc IS NULL
  AND {_same('t', 's')}
  AND NOT EXISTS (
      SELECT 1 FROM {TABLE} x
      WHERE {_same('x', 's')}
        AND x.event_time_utc = s.event_time_utc
  );
"""

_INSERT_COLS = ", ".join(COLUMNS)
_SELECT_COLS = ", ".join(f"s.{c}" for c in COLUMNS)

# Rule 2: add detections that have a time. Exact repeats are skipped.
INSERT_TIMED_SQL = f"""
INSERT INTO {TABLE} (event_id, {_INSERT_COLS})
SELECT (SELECT COALESCE(MAX(event_id), 0) FROM {TABLE})
       + ROW_NUMBER() OVER (ORDER BY s.event_date, s.event_time_utc, s.latitude, s.longitude),
       {_SELECT_COLS}
FROM (SELECT DISTINCT ON (latitude, longitude, event_date, event_time_utc, confidence_score, source_system) *
      FROM {STAGING}
      WHERE event_time_utc IS NOT NULL) s
ON CONFLICT (latitude, longitude, event_date, event_time_utc, confidence_score, source_system)
DO NOTHING;
"""

# Rule 3: add a blank-time detection only if that observation isn't stored.
INSERT_BLANK_SQL = f"""
INSERT INTO {TABLE} (event_id, {_INSERT_COLS})
SELECT (SELECT COALESCE(MAX(event_id), 0) FROM {TABLE})
       + ROW_NUMBER() OVER (ORDER BY s.event_date, s.latitude, s.longitude),
       {_SELECT_COLS}
FROM (SELECT DISTINCT ON (latitude, longitude, event_date, confidence_score, source_system) *
      FROM {STAGING}
      WHERE event_time_utc IS NULL) s
WHERE NOT EXISTS (
    SELECT 1 FROM {TABLE} t WHERE {_same('t', 's')}
)
ON CONFLICT (latitude, longitude, event_date, event_time_utc, confidence_score, source_system)
DO NOTHING;
"""


def ensure_schema(connection) -> None:
    """Create or upgrade the Fire_Events table and its indexes."""
    connection.execute(text(CREATE_TABLE_SQL))
    for sql in ADD_COLUMNS_SQL:
        connection.execute(text(sql))
    connection.execute(text(DROP_OLD_UNIQUE_INDEX_SQL))
    connection.execute(text(DEDUPE_EXISTING_SQL))
    connection.execute(text(DROP_SUPERSEDED_BLANKS_SQL))
    connection.execute(text(CREATE_UNIQUE_INDEX_SQL))
    for sql in CREATE_INDEXES_SQL:
        connection.execute(text(sql))


def prepare(df: pd.DataFrame, default_source: str) -> pd.DataFrame:
    """Give a detections frame the column types the table expects."""
    out = pd.DataFrame(index=df.index)
    for col in ["weather_id", "topo_id", "fuel_id", "facility_id"]:
        values = df[col] if col in df.columns else pd.Series(pd.NA, index=df.index)
        out[col] = pd.to_numeric(values, errors="coerce").astype("Int64")
    out["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
    out["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
    out["event_date"] = pd.to_datetime(df["event_date"], errors="coerce").dt.date
    if "event_time_utc" in df.columns:
        out["event_time_utc"] = pd.to_datetime(df["event_time_utc"], errors="coerce", utc=True)
    else:
        out["event_time_utc"] = pd.NaT
    out["confidence_score"] = (
        pd.to_numeric(df["confidence_score"], errors="coerce").round().astype("Int64")
    )
    if "confidence_rating" in df.columns:
        out["confidence_rating"] = df["confidence_rating"].astype("string")
    else:
        out["confidence_rating"] = pd.Series(pd.NA, index=df.index, dtype="string")
    source = df["source_system"] if "source_system" in df.columns else pd.Series(index=df.index, dtype="object")
    out["source_system"] = source.fillna(default_source)
    return out.dropna(subset=["latitude", "longitude", "event_date"]).reset_index(drop=True)


def upsert_detections(connection, df: pd.DataFrame) -> int:
    """
    Add detections without touching rows from the other feed.

    Returns how many rows the table grew by. Call ensure_schema() first.
    """
    if df.empty:
        return 0

    before = connection.execute(text(f"SELECT COUNT(*) FROM {TABLE}")).scalar()

    connection.execute(text(f"DROP TABLE IF EXISTS {STAGING};"))
    df[COLUMNS].to_sql(STAGING, con=connection, if_exists="replace", index=False, method="multi")
    try:
        connection.execute(text(FILL_BLANK_TIMES_SQL))
        connection.execute(text(INSERT_TIMED_SQL))
        connection.execute(text(INSERT_BLANK_SQL))
        connection.execute(text(DROP_SUPERSEDED_BLANKS_SQL))
    finally:
        connection.execute(text(f"DROP TABLE IF EXISTS {STAGING};"))

    after = connection.execute(text(f"SELECT COUNT(*) FROM {TABLE}")).scalar()
    return after - before
