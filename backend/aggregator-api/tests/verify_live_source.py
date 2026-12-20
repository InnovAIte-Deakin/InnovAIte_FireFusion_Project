"""Read-only preflight; no writes, broker messages, or credential output."""
import asyncio
from datetime import datetime, timezone
import numpy as np

from app.internal.repositories.aggregator_repository import AggregatorRepository
from shared.convlstm_transport import expected_window, assemble_verified_source

async def main():
    start, end = expected_window(datetime.now(timezone.utc))
    coverage, detections, weather = await AggregatorRepository().get_verified_forecast_data(start, end)
    with np.load("/code/models/convlstm_grid_axes.npz") as axes:
        tensor = await asyncio.to_thread(assemble_verified_source, coverage, detections,
                                         weather, start, end, axes["lats"], axes["lons"])
    print("Verified source window:", start.isoformat(), end.isoformat())
    print("Tensor shape:", tensor.shape, "positive fire cells:", int(tensor[..., 7].sum()))

if __name__ == "__main__":
    asyncio.run(main())
