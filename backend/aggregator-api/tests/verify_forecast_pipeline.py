"""Disposable Compose CI only: genuine checkpoint, explicitly synthetic data.

No direct queue publication or Redis seeding: SQL fixture -> Aggregator
notification -> broker -> model -> cache -> REST/WebSocket.
"""
import asyncio
from datetime import datetime, timezone
import json
import os

import httpx
import numpy as np
from psycopg import AsyncConnection
import websockets

from shared.convlstm_transport import expected_window, assemble_verified_source
from app.internal.repositories.aggregator_repository import AggregatorRepository

async def main():
    if os.environ.get("ALLOW_DISPOSABLE_FORECAST_FIXTURE") != "1":
        raise RuntimeError("Explicit disposable stack opt-in required")
    url = os.environ["RELATIONAL_DB_URL"]
    if "@relational-db:5432/postgres" not in url:
        raise RuntimeError("Only the disposable Compose database is supported")
    start, end = expected_window(datetime.now(timezone.utc))
    # Avoid beginning a long integration run just before the next slot rotates.
    with np.load("/code/models/convlstm_grid_axes.npz") as axes:
        lats, lons = axes["lats"].tolist(), axes["lons"].tolist()
    async with httpx.AsyncClient(base_url="http://firefusion-api:8080", timeout=20) as client:
        before = (await client.get("/api/bushfire-forecast")).json()
        assert before["meta"]["status"] == "unavailable", before["meta"]
        async with websockets.connect("ws://firefusion-api:8080/api/ws", max_size=32*1024*1024) as ws:
            async with await AsyncConnection.connect(url) as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SET LOCAL TIME ZONE 'UTC'")
                    await cur.execute("""
                        CREATE TEMP TABLE fixture_grid AS
                        SELECT 10000000 + (a.i-1)*200+b.j AS id,
                               a.lat, b.lon, a.i-1 AS grid_row, b.j-1 AS grid_col
                        FROM unnest(%s::float8[]) WITH ORDINALITY a(lat,i)
                        CROSS JOIN unnest(%s::float8[]) WITH ORDINALITY b(lon,j)
                    """, (lats,lons))
                    await cur.execute("""
                        INSERT INTO location_registry(location_id,grid_latitude,grid_longitude,grid_row,grid_col)
                        SELECT id,lat,lon,grid_row,grid_col FROM fixture_grid
                    """)
                    await cur.execute("""
                        CREATE TEMP TABLE fixture_time AS
                        SELECT 10000000 + i AS id, %s::timestamptz + i*interval '1 hour' AS stamp
                        FROM generate_series(0,359) i
                    """, (start,))
                    await cur.execute("""
                        INSERT INTO time_registry(time_id,datetime_record)
                        SELECT id,stamp FROM fixture_time
                    """)
                    # Generate 10.2 million hourly fixture rows lazily in SQL
                    # rather than physically writing them to the disposable DB.
                    # The repository still executes its real hourly aggregation.
                    await cur.execute("""
                        ALTER TABLE weather_observation RENAME TO weather_observation_ci_original;
                        CREATE VIEW weather_observation AS
                        SELECT g.location_id, t.time_id,
                               g.grid_latitude AS original_latitude,
                               g.grid_longitude AS original_longitude,
                               20 + (t.time_id-10000000)%12 AS era5land_temperature_2m_c,
                               10::float8 AS era5_dewpoint_temperature_2m_c,
                               0::float8 AS era5_total_precipitation,
                               2::float8 AS era5_u_component_of_wind_10m,
                               3::float8 AS era5_v_component_of_wind_10m,
                               100::float8 AS era5land_surface_solar_radiation_downwards,
                               21::float8 AS era5land_skin_temperature_c
                        FROM location_registry g CROSS JOIN time_registry t
                        WHERE g.location_id > 10000000
                          AND t.time_id BETWEEN 10000000 AND 10000359
                    """)
                    # The proposed evidence contract is supplied only here, on CI.
                    await cur.execute("""
                        CREATE TABLE forecast_verified_firms_coverage(bucket_at timestamptz PRIMARY KEY);
                        CREATE TABLE forecast_verified_firms_incidents(bucket_at timestamptz, incident_id integer);
                        INSERT INTO forecast_verified_firms_coverage SELECT stamp FROM fixture_time WHERE (id-10000000)%12=0;
                        INSERT INTO fire_incident_record
                            (incident_id,location_id,time_id,original_latitude,original_longitude,record_type,source)
                        SELECT 10000001,g.id,t.id,g.lat+0.01,g.lon+0.01,'ACTIVE','NASA_FIRMS'
                        FROM fixture_grid g CROSS JOIN fixture_time t
                        WHERE g.grid_row=50 AND g.grid_col=50 AND t.id=10000348;
                        INSERT INTO forecast_verified_firms_incidents
                        SELECT stamp,10000001 FROM fixture_time WHERE id=10000348;
                        NOTIFY fire_events_channel, 'isolated forecast fixture';
                    """)
                await conn.commit()
            print("Synthetic database fixture committed; validating database coordinate round trip", flush=True)
            coverage, detections, weather = await AggregatorRepository().get_verified_forecast_data(start, end)
            tensor = await asyncio.to_thread(assemble_verified_source, coverage, detections, weather, start, end, lats, lons)
            assert tensor.shape == (30, 142, 200, 8)
            np.testing.assert_allclose(tensor[..., 0], 25.5)
            assert tensor[..., 7].sum() == 1
            del tensor, weather
            print("Database input validated; waiting for actual model output", flush=True)
            received = json.loads(await asyncio.wait_for(ws.recv(), timeout=720))
            response = await client.get("/api/bushfire-forecast")
            response.raise_for_status()
            served = response.json()
            assert received["type"] == served["type"] == "FeatureCollection"
            assert received["meta"]["status"] == served["meta"]["status"] == "live"
            assert received["meta"]["generated_at"] == served["meta"]["generated_at"]
            assert served["meta"]["stale_after_seconds"] == 46800
            assert received["features"] == served["features"]
            for f in served["features"]:
                assert 1 <= f["properties"]["risk_factor"] <= 5
                assert 0 <= f["properties"]["fire_probability"] <= 1
            print(f"Actual checkpoint output reached REST and WebSocket: {len(served['features'])} features")
            # Remove fixture before later tests, including diagnostic REST routes.
            async with await AsyncConnection.connect(url) as conn:
                async with conn.cursor() as cur:
                    await cur.execute("""
                        DROP TABLE forecast_verified_firms_incidents, forecast_verified_firms_coverage;
                        DELETE FROM fire_incident_record WHERE incident_id=10000001;
                        DROP VIEW weather_observation;
                        ALTER TABLE weather_observation_ci_original RENAME TO weather_observation;
                        DELETE FROM time_registry WHERE time_id BETWEEN 10000000 AND 10000359;
                        DELETE FROM location_registry WHERE location_id>10000000;
                    """)
                await conn.commit()

if __name__ == "__main__":
    asyncio.run(main())
