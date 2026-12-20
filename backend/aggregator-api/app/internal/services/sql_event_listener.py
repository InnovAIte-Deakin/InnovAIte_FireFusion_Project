import asyncio
import logging
from psycopg import AsyncConnection
from .aggregator_service import AggregatorService
from ...config.config import environment

logger = logging.getLogger(__name__)


async def poll_verified_forecasts(aggregator_service):
    while True:
        try:
            await aggregator_service.handle_events_update()
        except Exception:
            logger.exception("Forecast polling failed; will retry")
        await asyncio.sleep(300)


async def sql_event_listener(aggregator_service: AggregatorService):
    poll = asyncio.create_task(poll_verified_forecasts(aggregator_service))
    try:
        while True:
            try:
                async with await AsyncConnection.connect(environment.relational_db_url, autocommit=True) as connection:
                    await connection.execute("LISTEN fire_events_channel;")
                    async for notify in connection.notifies():
                        try:
                            await aggregator_service.handle_events_update()
                        except Exception:
                            logger.exception("Forecast notification failed; continuing to listen")
            except Exception:
                logger.exception("Database notification listener failed; retrying")
                await asyncio.sleep(5)
    finally:
        poll.cancel()
        try:
            await poll
        except asyncio.CancelledError:
            pass
