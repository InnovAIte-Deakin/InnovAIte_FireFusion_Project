from psycopg import AsyncConnection

from ..models.fire_event import FireEvent
from ..models.fire_incident_v2 import FireIncidentV2
from ..models.fire_risk_source import FireRiskSourceRecord
from ...config.config import environment


# Existing query used by the current Backend event pipeline.
# This reads from the older fire_events_full PostgreSQL view and is kept
# available while the newer Data Engineering schema is introduced.
RECENT_DATA_SQL_QUERY = """
    SELECT *
    FROM fire_events_full
    WHERE event_date >= CURRENT_DATE - make_interval(days => %s)
    ORDER BY event_date DESC
"""


# Query used to retrieve fire incidents from the newer Data Engineering schema.
# Fire_Incident_Record is joined with Location_Registry and Time_Registry.
RECENT_FIRE_INCIDENTS_V2_SQL = """
    SELECT
        fir.incident_id,
        fir.location_id,
        fir.time_id,
        fir.original_latitude,
        fir.original_longitude,
        fir.record_type,
        fir.source,
        fir.satellite,
        fir.instrument,
        fir.acq_date,
        fir.acq_time,
        fir.brightness_ti4,
        fir.brightness_ti5,
        fir.frp,
        fir.confidence,
        fir.daynight,

        lr.grid_latitude,
        lr.grid_longitude,
        lr.region_name,

        tr.datetime_record,
        tr.season

    FROM fire_incident_record fir

    JOIN location_registry lr
        ON fir.location_id = lr.location_id

    JOIN time_registry tr
        ON fir.time_id = tr.time_id

    WHERE tr.datetime_record >= NOW() - make_interval(days => %s)
      AND fir.record_type IS NOT NULL AND fir.source IS NOT NULL

    ORDER BY tr.datetime_record DESC
"""


# Retrieve the weather observations and corresponding fire-state labels
# required to construct the ConvLSTM input.
#
# Each record contains:
#   - Seven ERA5 weather features.
#   - One exact-time fire-state label.
#   - Canonical grid coordinates and indices.
#   - The observation timestamp.
#
# A missing fire_occurrence record produces NULL for is_burning.
# NULL must remain unknown and must not be treated as a confirmed
# non-burning observation.
FIRE_RISK_SOURCE_SQL = """
    SELECT
        wo.location_id,
        wo.time_id,

        tr.datetime_record,

        lr.grid_latitude,
        lr.grid_longitude,
        lr.grid_row,
        lr.grid_col,
        lr.region_name,

        wo.era5land_temperature_2m_c,
        wo.era5_dewpoint_temperature_2m_c,
        wo.era5_total_precipitation,
        wo.era5_u_component_of_wind_10m,
        wo.era5_v_component_of_wind_10m,
        wo.era5land_surface_solar_radiation_downwards,
        wo.era5land_skin_temperature_c,

        fo.is_burning

    FROM weather_observation wo

    JOIN location_registry lr
        ON wo.location_id = lr.location_id

    JOIN time_registry tr
        ON wo.time_id = tr.time_id

    LEFT JOIN LATERAL (
        SELECT
            MAX(occurrence.fire_occurred) AS is_burning
        FROM fire_occurrence occurrence
        WHERE occurrence.location_id = wo.location_id
          AND occurrence.event_time = tr.datetime_record
    ) fo ON TRUE

    WHERE tr.datetime_record >= NOW() - make_interval(hours => %s)

    ORDER BY
        wo.location_id,
        tr.datetime_record ASC
"""


class AggregatorRepository:

    def __init__(self):
        # Database connection URL supplied through Aggregator API
        # environment configuration.
        self.db_url = environment.relational_db_url

    async def get_recent_events(
        self,
        days: int = 14
    ) -> list[FireEvent]:

        async with await AsyncConnection.connect(
            self.db_url
        ) as connection:

            async with connection.cursor() as cursor:

                await cursor.execute(
                    RECENT_DATA_SQL_QUERY,
                    (days,)
                )

                if cursor.description is None:
                    return []

                columns = [
                    description[0]
                    for description in cursor.description
                ]

                rows: list[tuple] = await cursor.fetchall()

                return [
                    FireEvent(**dict(zip(columns, row)))
                    for row in rows
                ]

    async def get_recent_fire_incidents_v2(
        self,
        days: int = 14
    ) -> list[FireIncidentV2]:

        async with await AsyncConnection.connect(
            self.db_url
        ) as connection:

            async with connection.cursor() as cursor:

                await cursor.execute(
                    RECENT_FIRE_INCIDENTS_V2_SQL,
                    (days,)
                )

                if cursor.description is None:
                    return []

                columns = [
                    description[0]
                    for description in cursor.description
                ]

                rows: list[tuple] = await cursor.fetchall()

                return [
                    FireIncidentV2(
                        **dict(zip(columns, row))
                    )
                    for row in rows
                ]

    async def get_fire_risk_source_data(
        self,
        hours: int = 720
    ) -> list[FireRiskSourceRecord]:
        """
        Retrieve Data Engineering weather observations and fire-state
        labels required to construct the AI Modelling forecast request.

        Source relationships:

            weather_observation
                -> location_registry
                -> time_registry
                -> fire_occurrence

        The seven ERA5 features are read directly from
        weather_observation.

        Fire-state labels are matched using location_id and the exact
        observation timestamp.

        Missing fire-state labels remain None. They must not be
        interpreted as confirmed non-burning observations.
        """

        async with await AsyncConnection.connect(
            self.db_url
        ) as connection:

            async with connection.cursor() as cursor:

                await cursor.execute(
                    FIRE_RISK_SOURCE_SQL,
                    (hours,)
                )

                if cursor.description is None:
                    return []

                columns = [
                    description[0]
                    for description in cursor.description
                ]

                rows: list[tuple] = await cursor.fetchall()

                return [
                    FireRiskSourceRecord(
                        **dict(zip(columns, row))
                    )
                    for row in rows
                ]
    async def get_verified_forecast_rows(self, start, end):
        """Read only an explicitly verified DE projection; do not infer coverage.

        The view is a proposed cross-stream contract, not part of the current
        Supabase schema. Absence must prevent a new forecast.
        """
        async with await AsyncConnection.connect(self.db_url) as connection:
            async with connection.cursor() as cursor:
                await cursor.execute("""
                    SELECT observation_at, grid_row, grid_col,
                           grid_latitude, grid_longitude,
                           era5land_temperature_2m_c,
                           era5_dewpoint_temperature_2m_c,
                           era5_total_precipitation,
                           era5_u_component_of_wind_10m,
                           era5_v_component_of_wind_10m,
                           era5land_surface_solar_radiation_downwards,
                           era5land_skin_temperature_c, is_burning
                    FROM forecast_verified_convlstm_input
                    WHERE observation_at BETWEEN %s AND %s
                    LIMIT 852001
                """, (start, end))
                return await cursor.fetchall()
