import logging
from psycopg import AsyncConnection
from .aggregator_service import AggregatorService
from ...config.config import environment

logger = logging.getLogger(__name__)


async def sql_event_listener(aggregator_service: AggregatorService):
    async with await AsyncConnection.connect(environment.relational_db_url, autocommit=True) as connection:
        await connection.execute("LISTEN fire_events_channel;")
        async for notify in connection.notifies():
            try:
                await aggregator_service.handle_events_update()
            except Exception:
                logger.exception("Forecast notification failed; continuing to listen")
