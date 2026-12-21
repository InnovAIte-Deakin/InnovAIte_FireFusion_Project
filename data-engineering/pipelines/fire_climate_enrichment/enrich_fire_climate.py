import pandas as pd
from pathlib import Path

BASE_DIR = Path("data-engineering/pipelines/fire_climate_enrichment")

FIRE_FILE = BASE_DIR / "sample_fires.csv"

WEATHER_FILE = Path(
    "data-engineering/pipelines/realtime_weather/output/realtime_weather_validated.csv"
)

OUTPUT_FILE = BASE_DIR / "sample_fires_dual_climate_enriched.csv"


def load_sample_fires():
    df = pd.read_csv(FIRE_FILE)
    df["fire_datetime"] = pd.to_datetime(df["fire_datetime"])
    df["record_year_month"] = df["fire_datetime"].dt.strftime("%Y-%m")
    return df


def load_weather():
    return pd.read_csv(WEATHER_FILE)


class EnsoInputError(ValueError):
    """The selected processed ENSO file cannot be used for enrichment."""


def load_enso(enso_file):
    try:
        with Path(enso_file).open("rb") as source:
            enso = pd.read_csv(source, dtype={"oni_lag6m": float})
    except (OSError, ValueError) as exc:
        raise EnsoInputError(f"{enso_file}: {exc}") from exc

    required = {"record_year_month", "oni_anomaly", "enso_phase", "oni_lag6m"}
    missing = required.difference(enso.columns)
    if missing:
        raise EnsoInputError(f"{enso_file}: missing columns: {', '.join(sorted(missing))}")
    if enso.empty:
        raise EnsoInputError(f"{enso_file}: no ENSO records")
    months = enso["record_year_month"].astype("string")
    if not months.str.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", na=False).all():
        raise EnsoInputError(f"{enso_file}: record_year_month must be YYYY-MM")
    enso["oni_anomaly"] = pd.to_numeric(enso["oni_anomaly"], errors="coerce")
    return enso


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
    enso = enso.copy()
    # Older processed snapshots can label a missing anomaly as Neutral.
    enso["enso_phase"] = enso["enso_phase"].where(enso["oni_anomaly"].notna())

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
    enriched.loc[age.isna(), "enso_match_status"] = "unmatched"
    enriched["enso_source_month"] = source_month.strftime("%Y-%m")

    return enriched


def main(enso_file):
    enso = load_enso(enso_file)
    fires = load_sample_fires()
    weather = load_weather()

    enriched = enrich_with_weather(fires, weather)
    enriched = enrich_with_enso(enriched, enso)

    enriched.to_csv(OUTPUT_FILE, index=False)

    print("Dual climate enrichment completed.")
    print(f"Output saved to: {OUTPUT_FILE}")
    print(enriched)


def cli(argv=None):
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--enso-file", type=Path, required=True, metavar="PATH",
                        help="Processed ENSO CSV, absolute or relative to the working directory")
    args = parser.parse_args(argv)
    try:
        main(args.enso_file)
    except EnsoInputError as exc:
        parser.error(f"--enso-file: {exc}")


if __name__ == "__main__":
    cli()
