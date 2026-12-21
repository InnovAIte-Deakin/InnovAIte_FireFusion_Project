import logging
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)
MAX_ENSO_AGE_MONTHS = 2

BASE_DIR = Path("data-engineering/pipelines/fire_climate_enrichment")

FIRE_FILE = BASE_DIR / "sample_fires.csv"

WEATHER_FILE = Path(
    "data-engineering/pipelines/realtime_weather/output/realtime_weather_validated.csv"
)

ENSO_FILE = Path(
    "data-engineering/data/processed/noaa_cpc_enso_oni_processed_20260906.csv"
)

OUTPUT_FILE = BASE_DIR / "sample_fires_dual_climate_enriched.csv"


def load_sample_fires():
    df = pd.read_csv(FIRE_FILE)
    df["fire_datetime"] = pd.to_datetime(df["fire_datetime"])
    df["record_year_month"] = df["fire_datetime"].dt.strftime("%Y-%m")
    return df


def load_weather():
    return pd.read_csv(WEATHER_FILE)


def load_enso():
    return pd.read_csv(ENSO_FILE)


def enrich_with_weather(fires, weather):
    weather_fields = weather[
        [
            "location_id",
            "temperature_c",
            "wind_speed_kmh",
            "relative_humidity",
            "source_system",
        ]
    ]

    return fires.merge(
        weather_fields,
        on="location_id",
        how="left"
    )


def enrich_with_enso(fires, enso):
    fires = fires.copy()
    # Skip unusable readings before the join so they cannot hide a valid prior month.
    enso = enso.assign(oni_anomaly=pd.to_numeric(enso["oni_anomaly"], errors="coerce"))
    enso = enso.loc[np.isfinite(enso["oni_anomaly"])].copy()

    fires["enso_match_date"] = pd.to_datetime(
        fires["record_year_month"] + "-01"
    )

    enso["enso_source_month"] = pd.to_datetime(
        enso["record_year_month"] + "-01"
    ).astype(fires["enso_match_date"].dtype)

    enso_fields = enso[
        [
            "oni_anomaly",
            "enso_phase",
            "oni_lag6m",
            "enso_source_month",
        ]
    ].sort_values("enso_source_month")

    fires = fires.sort_values("enso_match_date")

    enriched = pd.merge_asof(
        fires,
        enso_fields,
        left_on="enso_match_date",
        right_on="enso_source_month",
        direction="backward"
    )

    fire_month = enriched["enso_match_date"].dt
    source_month = enriched["enso_source_month"].dt
    age = (fire_month.year - source_month.year) * 12 + fire_month.month - source_month.month
    enriched["enso_age_months"] = age.astype("Int64")
    enriched["enso_match_status"] = "prior"
    enriched.loc[age.eq(0), "enso_match_status"] = "exact"
    enriched["enso_source_month"] = source_month.strftime("%Y-%m")

    # Keep the rejected centre and age for audit, but withhold all its features.
    unmatched = age.isna() | age.gt(MAX_ENSO_AGE_MONTHS)
    enriched.loc[unmatched, "enso_match_status"] = "unmatched"
    enriched.loc[unmatched, ["oni_anomaly", "enso_phase", "oni_lag6m"]] = pd.NA
    for month, group in enriched.loc[unmatched].groupby("record_year_month", observed=True):
        source = group["enso_source_month"].iloc[0]
        logger.warning(
            "ENSO missing for %s (%d fire rows). Latest valid centre: %s. Age limit: %d months.",
            month, len(group), source if pd.notna(source) else "none", MAX_ENSO_AGE_MONTHS,
        )

    return enriched


def main():
    fires = load_sample_fires()
    weather = load_weather()
    enso = load_enso()

    enriched = enrich_with_weather(fires, weather)
    enriched = enrich_with_enso(enriched, enso)

    enriched.to_csv(OUTPUT_FILE, index=False)

    print("Dual climate enrichment completed.")
    print(f"Output saved to: {OUTPUT_FILE}")
    print(enriched)


if __name__ == "__main__":
    main()
