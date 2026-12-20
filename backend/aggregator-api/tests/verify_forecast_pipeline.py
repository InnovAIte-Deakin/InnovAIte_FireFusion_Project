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
                        SELECT 10000000 + i AS id, %s::timestamptz + i*interval '12 hours' AS stamp
                        FROM generate_series(0,29) i
                    """, (start,))
                    await cur.execute("""
                        INSERT INTO time_registry(time_id,datetime_record)
                        SELECT id,stamp FROM fixture_time
                    """)
                    await cur.execute("""
                        INSERT INTO weather_observation
                         (weather_id,location_id,time_id,original_latitude,original_longitude,
                          era5land_temperature_2m_c,era5_dewpoint_temperature_2m_c,
                          era5_total_precipitation,era5_u_component_of_wind_10m,
                          era5_v_component_of_wind_10m,era5land_surface_solar_radiation_downwards,
                          era5land_skin_temperature_c)
                        SELECT 10000000+row_number() over (),g.id,t.id,g.lat,g.lon,20,10,0,2,3,100,21
                        FROM fixture_grid g CROSS JOIN fixture_time t
                    """)
                    # The proposed evidence contract is supplied only here, on CI.
                    await cur.execute("""
                        CREATE TABLE forecast_verified_firms_coverage(bucket_at timestamptz PRIMARY KEY);
                        CREATE TABLE forecast_verified_firms_incidents(bucket_at timestamptz, incident_id integer);
                        INSERT INTO forecast_verified_firms_coverage SELECT stamp FROM fixture_time;
                        INSERT INTO fire_incident_record
                            (incident_id,location_id,time_id,original_latitude,original_longitude,record_type,source)
                        SELECT 10000001,g.id,t.id,g.lat+0.01,g.lon+0.01,'ACTIVE','NASA_FIRMS'
                        FROM fixture_grid g CROSS JOIN fixture_time t
                        WHERE g.grid_row=50 AND g.grid_col=50 AND t.id=10000029;
                        INSERT INTO forecast_verified_firms_incidents
                        SELECT stamp,10000001 FROM fixture_time WHERE id=10000029;
                        NOTIFY fire_events_channel, 'isolated forecast fixture';
                    """)
                await conn.commit()
            print("Synthetic database fixture committed; validating database coordinate round trip", flush=True)
            coverage, detections, weather = await AggregatorRepository().get_verified_forecast_data(start, end)
            tensor = await asyncio.to_thread(assemble_verified_source, coverage, detections, weather, start, end, lats, lons)
            assert tensor.shape == (30, 142, 200, 8)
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
                        DELETE FROM weather_observation WHERE weather_id>10000000;
                        DELETE FROM time_registry WHERE time_id BETWEEN 10000000 AND 10000029;
                        DELETE FROM location_registry WHERE location_id>10000000;
                    """)
                await conn.commit()

if __name__ == "__main__":
    asyncio.run(main())
