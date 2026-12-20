BEGIN;

-- Sequences required by the Supabase schema.
CREATE SEQUENCE IF NOT EXISTS public.aspect_points_aspect_id_seq AS bigint;
CREATE SEQUENCE IF NOT EXISTS public.bushfire_extents_incident_id_seq AS bigint;
CREATE SEQUENCE IF NOT EXISTS public.fire_incident_record_incident_id_seq AS integer;
CREATE SEQUENCE IF NOT EXISTS public.fire_occurrence_event_id_seq AS bigint;
CREATE SEQUENCE IF NOT EXISTS public.location_registry_location_id_seq AS integer;
CREATE SEQUENCE IF NOT EXISTS public.pipeline_run_log_run_id_seq AS integer;
CREATE SEQUENCE IF NOT EXISTS public.time_registry_time_id_seq AS integer;

-- 1. Location registry
CREATE TABLE IF NOT EXISTS public.location_registry (
    location_id integer NOT NULL DEFAULT nextval('public.location_registry_location_id_seq'),
    grid_latitude double precision NOT NULL,
    grid_longitude double precision NOT NULL,
    region_name character varying,
    grid_row integer,
    grid_col integer,
    CONSTRAINT location_registry_pkey PRIMARY KEY (location_id)
);

-- 2. Time registry
CREATE TABLE IF NOT EXISTS public.time_registry (
    time_id integer NOT NULL DEFAULT nextval('public.time_registry_time_id_seq'),
    datetime_record timestamp with time zone NOT NULL UNIQUE,
    season character varying,
    CONSTRAINT time_registry_pkey PRIMARY KEY (time_id)
);

-- 3. Weather observations
CREATE TABLE IF NOT EXISTS public.weather_observation (
    weather_id integer GENERATED ALWAYS AS IDENTITY,
    location_id integer NOT NULL,
    time_id integer,
    original_latitude double precision,
    original_longitude double precision,
    temperature_c double precision,
    wind_speed_kmh double precision,
    relative_humidity double precision,
    era5land_temperature_2m_c double precision,
    era5_dewpoint_temperature_2m_c double precision,
    era5_total_precipitation double precision,
    era5_u_component_of_wind_10m double precision,
    era5_v_component_of_wind_10m double precision,
    era5land_surface_solar_radiation_downwards double precision,
    era5land_skin_temperature_c double precision,
    CONSTRAINT weather_observation_pkey PRIMARY KEY (weather_id)
);

-- Ensure weather observations reference canonical location and time records.
-- NOT VALID preserves existing rows while enforcing the constraints
-- on new or updated records.

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'weather_observation_location_id_fkey'
          AND conrelid = 'public.weather_observation'::regclass
    ) THEN
        ALTER TABLE public.weather_observation
        ADD CONSTRAINT weather_observation_location_id_fkey
        FOREIGN KEY (location_id)
        REFERENCES public.location_registry(location_id)
        NOT VALID;
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'weather_observation_time_id_fkey'
          AND conrelid = 'public.weather_observation'::regclass
    ) THEN
        ALTER TABLE public.weather_observation
        ADD CONSTRAINT weather_observation_time_id_fkey
        FOREIGN KEY (time_id)
        REFERENCES public.time_registry(time_id)
        NOT VALID;
    END IF;
END
$$;


-- 4. Fire incident records
CREATE TABLE IF NOT EXISTS public.fire_incident_record (
    incident_id integer NOT NULL DEFAULT nextval('public.fire_incident_record_incident_id_seq'),
    location_id integer NOT NULL,
    time_id integer NOT NULL,
    original_latitude double precision NOT NULL,
    original_longitude double precision NOT NULL,
    record_type character varying NOT NULL
        CHECK (record_type::text = ANY (ARRAY['HISTORICAL', 'ACTIVE'])),
    source character varying NOT NULL,
    satellite character varying,
    instrument character varying,
    acq_date date,
    acq_time character varying,
    brightness_ti4 double precision,
    brightness_ti5 double precision,
    frp double precision,
    scan double precision,
    track double precision,
    confidence character varying,
    daynight character,
    version character varying,
    ingested_at timestamp with time zone NOT NULL DEFAULT now(),
    CONSTRAINT fire_incident_record_pkey PRIMARY KEY (incident_id),
    CONSTRAINT fire_incident_record_location_id_fkey
        FOREIGN KEY (location_id) REFERENCES public.location_registry(location_id),
    CONSTRAINT fire_incident_record_time_id_fkey
        FOREIGN KEY (time_id) REFERENCES public.time_registry(time_id)
);

-- The local legacy schema and seed run before this file. CREATE TABLE IF
-- NOT EXISTS does not update an existing table. Preserve legacy rows and
-- leave unknown provenance and weather values NULL.
ALTER TABLE public.location_registry
    ADD COLUMN IF NOT EXISTS grid_row integer,
    ADD COLUMN IF NOT EXISTS grid_col integer;
ALTER TABLE public.weather_observation
    ADD COLUMN IF NOT EXISTS era5land_temperature_2m_c double precision,
    ADD COLUMN IF NOT EXISTS era5_dewpoint_temperature_2m_c double precision,
    ADD COLUMN IF NOT EXISTS era5_total_precipitation double precision,
    ADD COLUMN IF NOT EXISTS era5_u_component_of_wind_10m double precision,
    ADD COLUMN IF NOT EXISTS era5_v_component_of_wind_10m double precision,
    ADD COLUMN IF NOT EXISTS era5land_surface_solar_radiation_downwards double precision,
    ADD COLUMN IF NOT EXISTS era5land_skin_temperature_c double precision;
ALTER TABLE public.fire_incident_record
    ADD COLUMN IF NOT EXISTS record_type character varying,
    ADD COLUMN IF NOT EXISTS source character varying,
    ADD COLUMN IF NOT EXISTS satellite character varying,
    ADD COLUMN IF NOT EXISTS instrument character varying,
    ADD COLUMN IF NOT EXISTS acq_date date,
    ADD COLUMN IF NOT EXISTS acq_time character varying,
    ADD COLUMN IF NOT EXISTS brightness_ti4 double precision,
    ADD COLUMN IF NOT EXISTS brightness_ti5 double precision,
    ADD COLUMN IF NOT EXISTS frp double precision,
    ADD COLUMN IF NOT EXISTS scan double precision,
    ADD COLUMN IF NOT EXISTS track double precision,
    ADD COLUMN IF NOT EXISTS confidence character varying,
    ADD COLUMN IF NOT EXISTS daynight character,
    ADD COLUMN IF NOT EXISTS version character varying,
    ADD COLUMN IF NOT EXISTS ingested_at timestamp with time zone;
ALTER TABLE public.fire_incident_record ALTER COLUMN ingested_at SET DEFAULT now();

-- 5. Fire occurrences
CREATE TABLE IF NOT EXISTS public.fire_occurrence (
    event_id bigint NOT NULL DEFAULT nextval('public.fire_occurrence_event_id_seq'),
    location_id bigint NOT NULL,
    event_time timestamp without time zone NOT NULL,
    confidence text,
    fire_brightness double precision,
    fire_radiative_power double precision,
    fire_occurred integer,
    CONSTRAINT fire_occurrence_pkey PRIMARY KEY (event_id)
);

-- 6. Bushfire extents
CREATE TABLE IF NOT EXISTS public.bushfire_extents (
    incident_id bigint NOT NULL,
    location_id bigint,
    original_latitude double precision,
    original_longitude double precision,
    time_id text,
    CONSTRAINT bushfire_extents_pkey PRIMARY KEY (incident_id)
);

-- 7. Aspect points
CREATE TABLE IF NOT EXISTS public.aspect_points (
    aspect_id bigint NOT NULL DEFAULT nextval('public.aspect_points_aspect_id_seq'),
    longitude double precision NOT NULL,
    latitude double precision NOT NULL,
    aspect_deg double precision NOT NULL
        CHECK (aspect_deg >= 0 AND aspect_deg <= 360),
    source text DEFAULT 'SRTM1 DEM aspect pipeline',
    created_at timestamp with time zone DEFAULT now(),
    CONSTRAINT aspect_points_pkey PRIMARY KEY (aspect_id)
);

-- 8. CFA district registry
CREATE TABLE IF NOT EXISTS public.cfa_district_registry (
    district_no integer NOT NULL,
    cfa_region text NOT NULL,
    headquarters_name text,
    location_id integer NOT NULL,
    reference_latitude real NOT NULL,
    reference_longitude real NOT NULL,
    source text,
    CONSTRAINT cfa_district_registry_pkey PRIMARY KEY (district_no)
);

-- 9. El Nino records
CREATE TABLE IF NOT EXISTS public.el_nino (
    enso_id bigint GENERATED ALWAYS AS IDENTITY,
    time_id bigint NOT NULL,
    datetime_record timestamp without time zone,
    record_year_month character varying,
    oni_anomaly numeric,
    enso_phase character varying,
    oni_lag6m numeric,
    original_source character varying,
    CONSTRAINT el_nino_pkey PRIMARY KEY (enso_id)
);

-- 10. Infrastructure assets
CREATE TABLE IF NOT EXISTS public.infrastructure_asset (
    asset_id integer GENERATED ALWAYS AS IDENTITY,
    location_id integer NOT NULL,
    original_latitude double precision,
    original_longitude double precision,
    facility_name text,
    risk_category text,
    suburb text,
    CONSTRAINT infrastructure_asset_pkey PRIMARY KEY (asset_id)
);

-- 11. Pipeline run log
CREATE TABLE IF NOT EXISTS public.pipeline_run_log (
    run_id integer NOT NULL DEFAULT nextval('public.pipeline_run_log_run_id_seq'),
    pipeline_name character varying NOT NULL,
    started_at timestamp with time zone NOT NULL DEFAULT now(),
    finished_at timestamp with time zone,
    status character varying NOT NULL DEFAULT 'RUNNING',
    sources_attempted text,
    sources_succeeded text,
    rows_fetched integer DEFAULT 0,
    rows_inserted integer DEFAULT 0,
    rows_skipped integer DEFAULT 0,
    error_message text,
    CONSTRAINT pipeline_run_log_pkey PRIMARY KEY (run_id)
);

-- 12. Topography profiles
CREATE TABLE IF NOT EXISTS public.topography_profile (
    topo_id integer GENERATED ALWAYS AS IDENTITY,
    location_id integer NOT NULL UNIQUE,
    original_latitude double precision,
    original_longitude double precision,
    elevation_meters double precision,
    slope_angle double precision,
    CONSTRAINT topography_profile_pkey PRIMARY KEY (topo_id)
);

-- 13. Vegetation conditions
CREATE TABLE IF NOT EXISTS public.vegetation_condition (
    veg_condition_id integer GENERATED ALWAYS AS IDENTITY,
    location_id integer NOT NULL,
    time_id integer NOT NULL,
    original_latitude double precision,
    original_longitude double precision,
    vegetation_class text,
    dryness_index double precision,
    soil_moisture double precision,
    source_system text,
    CONSTRAINT vegetation_condition_pkey PRIMARY KEY (veg_condition_id)
);

-- 14. Victorian emergency bushfire incidents
CREATE TABLE IF NOT EXISTS public.vic_emercency_bushfire_incident_realtime (
    id character varying NOT NULL,
    feed_type character varying,
    category1 character varying,
    category2 character varying,
    status character varying,
    name character varying,
    action character varying,
    location character varying,
    created timestamp with time zone,
    updated timestamp with time zone,
    size character varying,
    source_org character varying,
    source_title character varying,
    latitude double precision,
    longitude double precision,
    location_id integer,
    CONSTRAINT vic_emercency_bushfire_incident_realtime_pkey PRIMARY KEY (id)
);

-- Associate explicit sequences with their table columns.
ALTER SEQUENCE public.aspect_points_aspect_id_seq
    OWNED BY public.aspect_points.aspect_id;
ALTER SEQUENCE public.fire_incident_record_incident_id_seq
    OWNED BY public.fire_incident_record.incident_id;
ALTER SEQUENCE public.fire_occurrence_event_id_seq
    OWNED BY public.fire_occurrence.event_id;
ALTER SEQUENCE public.location_registry_location_id_seq
    OWNED BY public.location_registry.location_id;
ALTER SEQUENCE public.pipeline_run_log_run_id_seq
    OWNED BY public.pipeline_run_log.run_id;
ALTER SEQUENCE public.time_registry_time_id_seq
    OWNED BY public.time_registry.time_id;
-- 5. Indexes for Aggregator API joins and time-based queries.
CREATE INDEX IF NOT EXISTS idx_weather_observation_time_location
    ON public.weather_observation (time_id, location_id);

CREATE INDEX IF NOT EXISTS idx_fire_incident_record_time_location
    ON public.fire_incident_record (time_id, location_id);

COMMIT;
