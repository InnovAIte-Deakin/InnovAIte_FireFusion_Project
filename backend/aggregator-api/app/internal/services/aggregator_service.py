import asyncio
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from opentelemetry import trace
from psycopg import errors

from shared.convlstm_transport import assemble_verified_source, encode, expected_window, validate_window, load_spatial_mask
from .messaging_service import MessagingService
from ..repositories.aggregator_repository import AggregatorRepository

tracer = trace.get_tracer(__name__)
logger = logging.getLogger(__name__)


class AggregatorService:
    def __init__(self, messaging: MessagingService):
        self.repository = AggregatorRepository()
        self.messaging = messaging
        self._last_published = None
        self._lock = asyncio.Lock()
        self._mask = load_spatial_mask(os.getenv("CONVLSTM_SPATIAL_MASK_PATH"))

    async def handle_events_update(self):
        async with self._lock:
            await self._handle_events_update()

    async def _handle_events_update(self):
        with tracer.start_as_current_span(
            "aggregator.handle_events_update", kind=trace.SpanKind.PRODUCER
        ):
            start, end = expected_window(datetime.now(timezone.utc))
            if self._last_published == end:
                return
            try:
                coverage, detections, weather = await self.repository.get_verified_forecast_data(start, end)
                with np.load(Path("/code/models/convlstm_grid_axes.npz")) as axes:
                    tensor = await asyncio.to_thread(
                        assemble_verified_source, coverage, detections, weather, start, end, axes["lats"], axes["lons"], self._mask
                    )
                validate_window(end, datetime.now(timezone.utc))
                payload = await asyncio.to_thread(encode, tensor, self._mask)
            except (errors.UndefinedTable, errors.UndefinedColumn, ValueError, TypeError) as exc:
                logger.warning("No verified forecast input; preserving existing forecast: %s", exc)
                return
            await self.messaging.publish_to_forecast_model(payload, end)
            self._last_published = end
