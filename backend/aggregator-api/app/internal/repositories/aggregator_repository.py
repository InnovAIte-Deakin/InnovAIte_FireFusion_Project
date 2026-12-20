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


# Diagnostic weather endpoint. The verified queue path below supplies
# canonical indices and FIRMS labels. Do not infer labels here.
#
# Each record contains:
#   - Seven ERA5 weather features.
#   - One exact-time fire-state label.
#   - Canonical grid coordinates and indices.
#   - The observation timestamp.
#
# The shared schema does not guarantee model grid indices or verified coverage.
# These fields stay unknown in this diagnostic response.
FIRE_RISK_SOURCE_SQL = """
    SELECT
        wo.location_id,
        wo.time_id,

        tr.datetime_record,

        lr.grid_latitude,
        lr.grid_longitude,
        NULL::integer AS grid_row,
        NULL::integer AS grid_col,
        lr.region_name,

        wo.era5land_temperature_2m_c,
        wo.era5_dewpoint_temperature_2m_c,
        wo.era5_total_precipitation,
        wo.era5_u_component_of_wind_10m,
        wo.era5_v_component_of_wind_10m,
        wo.era5land_surface_solar_radiation_downwards,
        wo.era5land_skin_temperature_c,

        NULL::integer AS is_burning

    FROM weather_observation wo

    JOIN location_registry lr
        ON wo.location_id = lr.location_id

    JOIN time_registry tr
        ON wo.time_id = tr.time_id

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
        Retrieve raw diagnostic weather observations; not a live forecast input.

        Source relationships:

            weather_observation
                -> location_registry
                -> time_registry

        The seven ERA5 features are read directly from
        weather_observation.

        Model indices and fire-state labels are intentionally unknown here.
        The active forecast producer uses get_verified_forecast_data instead.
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
    async def get_verified_forecast_data(self, start, end):
        """Use ordinary DE tables; require an attestation for FIRMS coverage
        and incident identity. Existing source tags cannot distinguish samples.
        All rows are read in a single repeatable-read, read-only transaction.
        """
        async with await AsyncConnection.connect(self.db_url) as connection:
            async with connection.cursor() as cursor:
                await cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                await cursor.execute("SET LOCAL TIME ZONE 'UTC'")
                await cursor.execute("""
                    SELECT bucket_at FROM forecast_verified_firms_coverage
                    WHERE bucket_at BETWEEN %s AND %s
                    LIMIT 31
                """, (start, end))
                coverage = [row[0] for row in await cursor.fetchall()]
                await cursor.execute("""
                    SELECT v.bucket_at, fir.original_latitude, fir.original_longitude,
                           fir.record_type, fir.source
                    FROM forecast_verified_firms_incidents v
                    LEFT JOIN fire_incident_record fir ON fir.incident_id = v.incident_id
                    WHERE v.bucket_at BETWEEN %s AND %s
                """, (start, end))
                incident_rows = await cursor.fetchall()
                if any(row[3:] != ("ACTIVE", "NASA_FIRMS") for row in incident_rows):
                    raise ValueError("Verified incident reference is missing or not an active FIRMS record")
                detections = [row[:3] for row in incident_rows]
                await cursor.execute("""
                    SELECT date_bin(interval '12 hours', tr.datetime_record::timestamptz,
                                    TIMESTAMPTZ '1970-01-01 00:00:00+00'),
                           wo.original_latitude::double precision,
                           wo.original_longitude::double precision,
                           AVG(wo.era5land_temperature_2m_c),
                           AVG(wo.era5_dewpoint_temperature_2m_c),
                           AVG(wo.era5_total_precipitation),
                           AVG(wo.era5_u_component_of_wind_10m),
                           AVG(wo.era5_v_component_of_wind_10m),
                           AVG(wo.era5land_surface_solar_radiation_downwards),
                           AVG(wo.era5land_skin_temperature_c)
                    FROM weather_observation wo
                    JOIN time_registry tr ON wo.time_id = tr.time_id
                    WHERE tr.datetime_record::timestamptz >= %s
                      AND tr.datetime_record::timestamptz < %s + interval '12 hours'
                      AND tr.datetime_record::timestamptz = date_trunc('hour', tr.datetime_record::timestamptz)
                      AND (wo.era5land_temperature_2m_c IS NOT NULL
                           OR wo.era5_dewpoint_temperature_2m_c IS NOT NULL
                           OR wo.era5_total_precipitation IS NOT NULL
                           OR wo.era5_u_component_of_wind_10m IS NOT NULL
                           OR wo.era5_v_component_of_wind_10m IS NOT NULL
                           OR wo.era5land_surface_solar_radiation_downwards IS NOT NULL
                           OR wo.era5land_skin_temperature_c IS NOT NULL)
                    GROUP BY 1, 2, 3
                    HAVING COUNT(*) = 12
                       AND COUNT(DISTINCT tr.datetime_record::timestamptz) = 12
                       AND COUNT(wo.era5land_temperature_2m_c) = 12
                       AND COUNT(wo.era5_dewpoint_temperature_2m_c) = 12
                       AND COUNT(wo.era5_total_precipitation) = 12
                       AND COUNT(wo.era5_u_component_of_wind_10m) = 12
                       AND COUNT(wo.era5_v_component_of_wind_10m) = 12
                       AND COUNT(wo.era5land_surface_solar_radiation_downwards) = 12
                       AND COUNT(wo.era5land_skin_temperature_c) = 12
                    LIMIT 852001
                """, (start, end))
                return coverage, detections, await cursor.fetchall()
