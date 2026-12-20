# ConvLSTM integration verification

The forecast queue accepts a raw float32 tensor of shape 30 × 142 × 200 × 8
and an explicit UTC window-end header. The Model API scales seven weather
features once, retains the binary fire channel, runs the packaged trained
checkpoint and emits the existing GeoJSON contract. Local RabbitMQ permits
the 27,264,000-byte message.

The Aggregator reads weather and actual FIRMS coordinates from existing DE
tables. It uses the model axes rather than DE location IDs, and assigns zero
only in buckets whose FIRMS coverage is verified. Missing weather, duplicate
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
published southwest grid corners; the full 30-step grid is required until
AI Modelling confirms an explicit permitted missing-cell coverage policy.

Before live operation, validate source data using the read-only verification
script in the deployed Aggregator environment, confirm the bucket and weather
units with the source owners, verify the deployed broker message limit and
measure memory/inference time under deployed resource limits. The local SQL
migration does not migrate production.

CI creates an explicitly synthetic, disposable relational fixture, fires the
notification and waits for real checkpoint output through the broker, REST
and WebSocket. No synthetic input is permitted in a shared or deployed cache.
This proves integrated software flow, not live source provenance.
