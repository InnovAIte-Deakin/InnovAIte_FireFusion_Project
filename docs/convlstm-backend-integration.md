# ConvLSTM integration verification

The forecast queue now accepts only a raw little-endian float32 tensor of shape
30 × 142 × 200 × 8, with a timezone-aware window_end header. Model API scales the
seven environmental features once, retains the explicitly supplied binary fire
channel, runs the packaged trained checkpoint, and emits the existing GeoJSON
contract. Local RabbitMQ permits the 27,264,000-byte message.

## Open Data Engineering / AI Modelling dependency

The following read-only source projection is **proposed**, not an existing or
agreed Supabase object: forecast_verified_convlstm_input. In cooperation with
Data Engineering and AI Modelling, expose one row per model cell per 12-hour
UTC time step with the following fields:

- observation_at (timestamptz), grid_row, grid_col, grid_latitude, grid_longitude
  (canonical southwest grid corners from the published model axes).
- the seven ERA5 feature names in shared/convlstm_transport.py, unscaled and in
  the training units.
- is_burning, an explicitly validated 0 or 1.

A row must be emitted only when the environmental and fire observations are
verified against source provenance, including verified coverage for any zero.
The existing FIRMS pipeline can insert sample data tagged NASA_FIRMS; that tag
alone is not proof of a genuine detection. The current database cannot be
assumed to carry all required verified observations. Do not populate this view
from sample or historical rows by simply casting missing labels to zero.
The full 30-step window ending at the expected 00/12 UTC slot (one-hour
processing allowance) is required. Missing, duplicated or misaligned cells
produce no message and leave the previously cached forecast untouched.
The backend does not create or alter a live Supabase object.

Before enabling live operation, confirm the window semantics, weather units,
grid mapping, coverage policy and notification cadence with the source owners.
Verify the actual deployed broker accepts at least 27,264,000 bytes, and
measure peak model/aggregator memory and inference time. The local SQL migration
only makes the existing local schema compatible; it does not migrate production.
No synthetic input may be published into a shared or deployed prediction cache.

CI uses a synthetic tensor to exercise the actual checkpoint and separately
validates transport and HTTP contracts against a disposable Compose stack.
These tests are not proof of a genuine live-data forecast.
