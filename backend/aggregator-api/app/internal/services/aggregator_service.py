import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from opentelemetry import trace
from psycopg import errors

from shared.convlstm_transport import assemble, encode, expected_window, validate_window
from .messaging_service import MessagingService
from ..repositories.aggregator_repository import AggregatorRepository

tracer = trace.get_tracer(__name__)
logger = logging.getLogger(__name__)


class AggregatorService:
    def __init__(self, messaging: MessagingService):
        self.repository = AggregatorRepository()
        self.messaging = messaging

    async def handle_events_update(self):
        with tracer.start_as_current_span(
            "aggregator.handle_events_update", kind=trace.SpanKind.PRODUCER
        ):
            start, end = expected_window(datetime.now(timezone.utc))
            try:
                rows = await self.repository.get_verified_forecast_rows(start, end)
                with np.load(Path("/code/models/convlstm_grid_axes.npz")) as axes:
                    tensor = await asyncio.to_thread(
                        assemble, rows, start, end, axes["lats"], axes["lons"]
                    )
                validate_window(end, datetime.now(timezone.utc))
                payload = await asyncio.to_thread(encode, tensor)
            except (errors.UndefinedTable, errors.UndefinedColumn, ValueError, TypeError) as exc:
                logger.warning("No verified forecast input; preserving existing forecast: %s", exc)
                return
            await self.messaging.publish_to_forecast_model(payload, end)
