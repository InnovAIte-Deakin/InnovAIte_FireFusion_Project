# Fire Climate Enrichment

This pipeline enriches sample fire records with two climate signals:

1. Local weather data from the existing realtime weather pipeline
2. ENSO / ONI climate data from the NOAA CPC ENSO pipeline

## Inputs

Git ignores both local inputs. Place them at these paths relative to the repository root.

- `data-engineering/pipelines/fire_climate_enrichment/sample_fires.csv` with `fire_datetime` and `location_id`
- `data-engineering/pipelines/realtime_weather/output/realtime_weather_validated.csv` with `location_id`, `temperature_c`, `wind_speed_kmh`, `relative_humidity` and `source_system`

The processed ENSO CSV needs `record_year_month` (YYYY-MM), `oni_anomaly`,
`enso_phase` and `oni_lag6m`. The reader treats nonnumeric anomalies as
missing. Choose the snapshot at run time.

## Enriched fields

### Local weather
- `temperature_c`
- `wind_speed_kmh`
- `relative_humidity`

### ENSO
- `oni_anomaly`
- `enso_phase`
- `oni_lag6m`

The backward join looks for the latest season centre with a finite ONI anomaly
at or before the fire month. A missing anomaly cannot hide an earlier valid
reading. Use the centre only if it falls in the fire month or either of the
two previous calendar months. The existing `enso_match_date` is the first day
of the fire month.

| Column | Meaning |
|---|---|
| `enso_source_month` | Latest valid candidate's centre month, formatted as YYYY-MM, even when too old to use. |
| `enso_age_months` | Calendar months from that centre to the fire month. |
| `enso_match_status` | `exact` for the same month, `prior` for one or two months earlier, or `unmatched` otherwise. |

An unmatched fire stays in the CSV with all three ENSO fields empty. If no valid
candidate exists, the source month and age are also empty. The pipeline logs
one warning per affected fire month with a row count and the last valid centre,
if any. On a match the phase and lag come from the selected reading. A missing
`oni_lag6m` alone does not disqualify a reading.

For example, July's JJA reading includes August observations. A July fire can
match JJA in a historical dataset even though that reading was unavailable
on the fire date. Historical forecast replay requires the publication time and
the version then available. [NOAA CPC ONI](https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso/oni/v6/)

## Run

Run from the repository root with pandas installed. For an offline replay,
replace the example path with the processed ENSO CSV you want to use.

```bash
python data-engineering/pipelines/fire_climate_enrichment/enrich_fire_climate.py --enso-file path/to/processed.csv
```

To download NOAA data and enrich the fires in one run, use

```bash
python data-engineering/pipelines/enso/fetch_enso.py --enrich
```

The same flag works with `data-engineering/fetch_enso.py`.
With `--enrich`, the importer passes the processed CSV path to the join
after both CSV writes succeed. A failed import stops the run. Without
`--enrich`, the importer only refreshes the ENSO files.

Enrichment writes `sample_fires_dual_climate_enriched.csv` beside
`sample_fires.csv`. Check the command's exit status before using the result.
An earlier output can still be present after a failure.
