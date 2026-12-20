# ConvLSTM integration verification

The forecast queue accepts a raw float32 tensor of shape 30 × 142 × 200 × 8
and an explicit UTC window-end header. The Model API scales seven weather
features once, retains the binary fire channel, runs the packaged trained
checkpoint and emits the existing GeoJSON contract. Local RabbitMQ permits
the 27,264,000-byte message.

The Aggregator reads weather and actual FIRMS coordinates from existing DE
tables. It uses the model axes rather than DE location IDs, and assigns zero
only in buckets whose FIRMS coverage is verified. Missing required weather, duplicate
cells, missing coverage and invalid incident references prevent publication.
The training extraction averages twelve hourly ERA5/ERA5-Land values for
each interval; the repository requires all twelve unique hourly rows and
all seven values before calculating their arithmetic means. Bucket labels
are the start of completed UTC intervals, with the one-hour allowance.
Spatial aggregation and weather units must match the training source.
The notification listener also polls every five minutes to recover missed
notifications and avoids republishing the same window within a process.
The legacy fire-risk-inputs endpoint is diagnostic only; it does not assert
unverified fire labels or grid indices.

## Remaining cross-stream provenance requirement

The following two read-only evidence projections are **proposed**, not
asserted to exist in Supabase:

- forecast_verified_firms_coverage(bucket_at timestamptz): exactly one row
  per 00:00/12:00 UTC bucket with complete verified FIRMS coverage.
- forecast_verified_firms_incidents(bucket_at timestamptz, incident_id integer):
  verified genuine FIRMS incident IDs for those same buckets, aligned using the
  model's documented acquisition date/day-night convention.

Data Engineering must confirm how to attest coverage and row-level provenance.
The existing FIRMS extractor can insert sample rows marked NASA_FIRMS; neither
that tag nor a successful run log proves that every row is genuine. The backend
does not create these views, turn missing data into zero, modify DE ingestion,
or alter production Supabase. No forecast is generated if the projections are
absent or incomplete. Weather original coordinates must match the model's
published southwest grid corners; the full 30-step grid remains the default. An explicitly configured, approved
spatial footprint can restrict weather completeness and output polygons to
the intended region. The same mask must be configured on both services
(`CONVLSTM_SPATIAL_MASK_PATH`, with separate host variables
`AGGREGATOR_CONVLSTM_SPATIAL_MASK_PATH` and
`MODEL_CONVLSTM_SPATIAL_MASK_PATH` in Compose). The mask is a UTF-8 text file
of 142 lines of 200 binary digits ordered by the published grid axes.
Weather outside it is transmitted as NaN and set to zero after scaling,
as in training. Weather inside it must still be complete, verified and
finite; fire labels still require verified coverage. Differing masks at
the two services cause rejection rather than silent acceptance.

## Historical replay evidence (20 December 2026)

The Full-Stack lead used the Teams `forecaster_test_data.csv` and
`satellite_detections_within_fires.csv` locally with the original checkpoint
and scaler. 73 consecutive 12-hour buckets (25 November to 31 December
2021), 1,040,834 weather records, 14,257 consistently observed grid cells
and 77 labelled burning cell observations were extracted. 73 conflicting
duplicate grid observations were reproduced with the original training's
last-row-wins rule for offline evaluation only. The 43 inference windows
produced TP=8, FP=23, TN=612968, FN=52 (precision 25.81%, recall 13.33%,
F1 17.58%) under the observed-cell evaluation mask. These metrics describe
the local replay, not operational forecast accuracy; no threshold or
weight changes were made. No historical data was loaded into the live
database or cache.

The included `convlstm_historical_2021_mask.txt` is a derived historical
footprint (SHA-256 of source NPY:
`b872bc79ad20d78f137cc8095a1e99dbebc6313800d8a3dc2c186518e66b3e41`).
It is packaged for reproducibility and regression tests, **not enabled by
default or asserted to be an approved production footprint**. The old
dataset also contains feature-specific gaps inside observed cells; live
ingestion must supply all required features or agree a separate validated
feature-level missing-data policy. Do not use the historical mask as
evidence of current FIRMS coverage or weather availability.

Before live operation, validate source data using the read-only verification
script in the deployed Aggregator environment, confirm the bucket and weather
units with the source owners, verify the deployed broker message limit and
measure memory/inference time under deployed resource limits. The local SQL
migration does not migrate production.

CI creates an explicitly synthetic, disposable relational fixture, fires the
notification and waits for real checkpoint output through the broker, REST
and WebSocket. No synthetic input is permitted in a shared or deployed cache.
This proves integrated software flow, not live source provenance.
