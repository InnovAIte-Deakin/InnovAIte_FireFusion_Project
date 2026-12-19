--
-- PostgreSQL database dump
--

\restrict EaAAgHo7eLMVHzEcS7HExtAhsWVjfeuRfMcfBIlTneZDthzyTHGcxdKSGouWbdc

-- Dumped from database version 18.3 (Debian 18.3-1.pgdg13+1)
-- Dumped by pg_dump version 18.3 (Debian 18.3-1.pgdg13+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: aspect_points; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.aspect_points (
    aspect_id bigint NOT NULL,
    longitude double precision NOT NULL,
    latitude double precision NOT NULL,
    aspect_deg double precision NOT NULL,
    source text DEFAULT 'SRTM1 DEM aspect pipeline'::text,
    created_at timestamp with time zone DEFAULT now(),
    CONSTRAINT aspect_points_aspect_deg_check CHECK (((aspect_deg >= (0)::double precision) AND (aspect_deg <= (360)::double precision)))
);


ALTER TABLE public.aspect_points OWNER TO postgres;

--
-- Name: aspect_points_aspect_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.aspect_points_aspect_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.aspect_points_aspect_id_seq OWNER TO postgres;

--
-- Name: aspect_points_aspect_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.aspect_points_aspect_id_seq OWNED BY public.aspect_points.aspect_id;


--
-- Name: at_risk_infrastructure; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.at_risk_infrastructure (
    facility_id integer NOT NULL,
    facility_name text,
    category text,
    latitude real,
    longitude real,
    lga text
);


ALTER TABLE public.at_risk_infrastructure OWNER TO postgres;

--
-- Name: bushfire_extents; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.bushfire_extents (
    incident_id bigint NOT NULL,
    location_id bigint,
    original_latitude double precision,
    original_longitude double precision,
    time_id text
);


ALTER TABLE public.bushfire_extents OWNER TO postgres;

--
-- Name: bushfire_extents_incident_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.bushfire_extents_incident_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.bushfire_extents_incident_id_seq OWNER TO postgres;

--
-- Name: cfa_district_registry; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.cfa_district_registry (
    district_no integer NOT NULL,
    cfa_region text NOT NULL,
    headquarters_name text,
    location_id integer NOT NULL,
    reference_latitude real NOT NULL,
    reference_longitude real NOT NULL,
    source text
);


ALTER TABLE public.cfa_district_registry OWNER TO postgres;

--
-- Name: el_nino; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.el_nino (
    enso_id bigint NOT NULL,
    time_id bigint NOT NULL,
    datetime_record timestamp without time zone,
    record_year_month character varying,
    oni_anomaly numeric,
    enso_phase character varying,
    oni_lag6m numeric,
    original_source character varying
);


ALTER TABLE public.el_nino OWNER TO postgres;

--
-- Name: el_nino_enso_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.el_nino ALTER COLUMN enso_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.el_nino_enso_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: fire_events; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.fire_events (
    event_id integer NOT NULL,
    weather_id integer,
    topo_id integer,
    fuel_id integer,
    facility_id integer,
    latitude real,
    longitude real,
    event_date date,
    confidence_score integer,
    source_system text
);


ALTER TABLE public.fire_events OWNER TO postgres;

--
-- Name: fuel_and_vegetation; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.fuel_and_vegetation (
    fuel_id integer NOT NULL,
    latitude real,
    longitude real,
    record_date date,
    vegetation_class text,
    dryness_index real,
    soil_moisture real
);


ALTER TABLE public.fuel_and_vegetation OWNER TO postgres;

--
-- Name: topography; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.topography (
    topo_id integer NOT NULL,
    latitude real,
    longitude real,
    elevation_meters real,
    slope_angle real
);


ALTER TABLE public.topography OWNER TO postgres;

--
-- Name: weather_conditions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.weather_conditions (
    weather_id integer NOT NULL,
    latitude real,
    longitude real,
    record_date timestamp without time zone,
    temperature_c real,
    wind_speed_kmh real,
    relative_humidity real
);


ALTER TABLE public.weather_conditions OWNER TO postgres;

--
-- Name: fire_events_full; Type: VIEW; Schema: public; Owner: postgres
--

CREATE VIEW public.fire_events_full AS
 SELECT fire_events.event_id,
    fire_events.latitude,
    fire_events.longitude,
    fire_events.event_date,
    fire_events.confidence_score,
    weather_conditions.temperature_c,
    weather_conditions.wind_speed_kmh,
    weather_conditions.relative_humidity,
    topography.elevation_meters,
    topography.slope_angle,
    fuel_and_vegetation.vegetation_class,
    fuel_and_vegetation.dryness_index,
    fuel_and_vegetation.soil_moisture,
    at_risk_infrastructure.facility_name,
    at_risk_infrastructure.category
   FROM ((((public.fire_events
     LEFT JOIN public.weather_conditions ON ((fire_events.weather_id = weather_conditions.weather_id)))
     LEFT JOIN public.topography ON ((fire_events.topo_id = topography.topo_id)))
     LEFT JOIN public.fuel_and_vegetation ON ((fire_events.fuel_id = fuel_and_vegetation.fuel_id)))
     LEFT JOIN public.at_risk_infrastructure ON ((fire_events.facility_id = at_risk_infrastructure.facility_id)));


ALTER VIEW public.fire_events_full OWNER TO postgres;

--
-- Name: fire_incident_record; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.fire_incident_record (
    incident_id integer NOT NULL,
    location_id integer NOT NULL,
    time_id integer NOT NULL,
    original_latitude double precision NOT NULL,
    original_longitude double precision NOT NULL,
    record_type character varying NOT NULL,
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
    daynight character(1),
    version character varying,
    ingested_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT fire_incident_record_record_type_check CHECK (((record_type)::text = ANY (ARRAY['HISTORICAL'::text, 'ACTIVE'::text])))
);


ALTER TABLE public.fire_incident_record OWNER TO postgres;

--
-- Name: fire_incident_record_incident_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.fire_incident_record_incident_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.fire_incident_record_incident_id_seq OWNER TO postgres;

--
-- Name: fire_incident_record_incident_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.fire_incident_record_incident_id_seq OWNED BY public.fire_incident_record.incident_id;


--
-- Name: fire_occurrence; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.fire_occurrence (
    event_id bigint NOT NULL,
    location_id bigint NOT NULL,
    event_time timestamp without time zone NOT NULL,
    confidence text,
    fire_brightness double precision,
    fire_radiative_power double precision,
    fire_occurred integer
);


ALTER TABLE public.fire_occurrence OWNER TO postgres;

--
-- Name: fire_occurrence_event_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.fire_occurrence_event_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.fire_occurrence_event_id_seq OWNER TO postgres;

--
-- Name: fire_occurrence_event_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.fire_occurrence_event_id_seq OWNED BY public.fire_occurrence.event_id;


--
-- Name: infrastructure_asset; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.infrastructure_asset (
    asset_id integer NOT NULL,
    location_id integer NOT NULL,
    original_latitude double precision,
    original_longitude double precision,
    facility_name text,
    risk_category text,
    suburb text
);


ALTER TABLE public.infrastructure_asset OWNER TO postgres;

--
-- Name: infrastructure_asset_asset_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.infrastructure_asset ALTER COLUMN asset_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.infrastructure_asset_asset_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: location_registry; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.location_registry (
    location_id integer NOT NULL,
    grid_latitude double precision NOT NULL,
    grid_longitude double precision NOT NULL,
    region_name character varying,
    grid_row integer,
    grid_col integer
);


ALTER TABLE public.location_registry OWNER TO postgres;

--
-- Name: location_registry_location_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.location_registry_location_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.location_registry_location_id_seq OWNER TO postgres;

--
-- Name: location_registry_location_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.location_registry_location_id_seq OWNED BY public.location_registry.location_id;


--
-- Name: pipeline_run_log; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.pipeline_run_log (
    run_id integer NOT NULL,
    pipeline_name character varying NOT NULL,
    started_at timestamp with time zone DEFAULT now() NOT NULL,
    finished_at timestamp with time zone,
    status character varying DEFAULT 'RUNNING'::character varying NOT NULL,
    sources_attempted text,
    sources_succeeded text,
    rows_fetched integer DEFAULT 0,
    rows_inserted integer DEFAULT 0,
    rows_skipped integer DEFAULT 0,
    error_message text
);


ALTER TABLE public.pipeline_run_log OWNER TO postgres;

--
-- Name: pipeline_run_log_run_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.pipeline_run_log_run_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.pipeline_run_log_run_id_seq OWNER TO postgres;

--
-- Name: pipeline_run_log_run_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.pipeline_run_log_run_id_seq OWNED BY public.pipeline_run_log.run_id;


--
-- Name: time_registry; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.time_registry (
    time_id integer NOT NULL,
    datetime_record timestamp with time zone NOT NULL,
    season character varying
);


ALTER TABLE public.time_registry OWNER TO postgres;

--
-- Name: time_registry_time_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.time_registry_time_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.time_registry_time_id_seq OWNER TO postgres;

--
-- Name: time_registry_time_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.time_registry_time_id_seq OWNED BY public.time_registry.time_id;


--
-- Name: topography_profile; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.topography_profile (
    topo_id integer NOT NULL,
    location_id integer NOT NULL,
    original_latitude double precision,
    original_longitude double precision,
    elevation_meters double precision,
    slope_angle double precision
);


ALTER TABLE public.topography_profile OWNER TO postgres;

--
-- Name: topography_profile_topo_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.topography_profile ALTER COLUMN topo_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.topography_profile_topo_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: vegetation_condition; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.vegetation_condition (
    veg_condition_id integer NOT NULL,
    location_id integer NOT NULL,
    time_id integer NOT NULL,
    original_latitude double precision,
    original_longitude double precision,
    vegetation_class text,
    dryness_index double precision,
    soil_moisture double precision,
    source_system text
);


ALTER TABLE public.vegetation_condition OWNER TO postgres;

--
-- Name: vegetation_condition_veg_condition_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.vegetation_condition ALTER COLUMN veg_condition_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.vegetation_condition_veg_condition_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: vic_emercency_bushfire_incident_realtime; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.vic_emercency_bushfire_incident_realtime (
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
    location_id integer
);


ALTER TABLE public.vic_emercency_bushfire_incident_realtime OWNER TO postgres;

--
-- Name: weather_observation; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.weather_observation (
    weather_id integer NOT NULL,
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
    era5land_skin_temperature_c double precision
);


ALTER TABLE public.weather_observation OWNER TO postgres;

--
-- Name: weather_observation_weather_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

ALTER TABLE public.weather_observation ALTER COLUMN weather_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.weather_observation_weather_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: aspect_points aspect_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aspect_points ALTER COLUMN aspect_id SET DEFAULT nextval('public.aspect_points_aspect_id_seq'::regclass);


--
-- Name: fire_incident_record incident_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.fire_incident_record ALTER COLUMN incident_id SET DEFAULT nextval('public.fire_incident_record_incident_id_seq'::regclass);


--
-- Name: fire_occurrence event_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.fire_occurrence ALTER COLUMN event_id SET DEFAULT nextval('public.fire_occurrence_event_id_seq'::regclass);


--
-- Name: location_registry location_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.location_registry ALTER COLUMN location_id SET DEFAULT nextval('public.location_registry_location_id_seq'::regclass);


--
-- Name: pipeline_run_log run_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.pipeline_run_log ALTER COLUMN run_id SET DEFAULT nextval('public.pipeline_run_log_run_id_seq'::regclass);


--
-- Name: time_registry time_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.time_registry ALTER COLUMN time_id SET DEFAULT nextval('public.time_registry_time_id_seq'::regclass);


--
-- Data for Name: aspect_points; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.aspect_points (aspect_id, longitude, latitude, aspect_deg, source, created_at) FROM stdin;
\.


--
-- Data for Name: at_risk_infrastructure; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.at_risk_infrastructure (facility_id, facility_name, category, latitude, longitude, lga) FROM stdin;
1	Healesville Primary School	School	-37.65	145.52	Yarra Ranges
2	Upper Yarra Reservoir	Water Supply	-37.68	145.92	Yarra Ranges
3	Bendigo Hospital	Hospital	-36.76	144.28	Greater Bendigo
4	Mt Buller Alpine Village	Tourism	-37.15	146.44	Mansfield
5	Mornington Community Centre	Community Facility	-38.22	145.04	Mornington Peninsula
6	Wangaratta Substation	Power Infrastructure	-36.36	146.31	Wangaratta
7	Ballarat Aged Care Home	Aged Care	-37.56	143.86	Ballarat
8	Warragul CFA Station	Emergency Services	-38.16	145.93	Baw Baw
9	Yarra Glen Kindergarten	Childcare	-37.66	145.37	Yarra Ranges
10	Lilydale Rail Hub	Transport	-37.76	145.35	Yarra Ranges
\.


--
-- Data for Name: bushfire_extents; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.bushfire_extents (incident_id, location_id, original_latitude, original_longitude, time_id) FROM stdin;
\.


--
-- Data for Name: cfa_district_registry; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.cfa_district_registry (district_no, cfa_region, headquarters_name, location_id, reference_latitude, reference_longitude, source) FROM stdin;
\.


--
-- Data for Name: el_nino; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.el_nino (enso_id, time_id, datetime_record, record_year_month, oni_anomaly, enso_phase, oni_lag6m, original_source) FROM stdin;
\.


--
-- Data for Name: fire_events; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.fire_events (event_id, weather_id, topo_id, fuel_id, facility_id, latitude, longitude, event_date, confidence_score, source_system) FROM stdin;
1	1	2	1	1	-37.67	145.7	2025-01-15	92	MODIS
2	2	3	2	\N	-37.74	145.12	2025-01-15	78	VIIRS
3	3	5	3	3	-36.77	144.3	2025-02-03	95	MODIS
4	4	6	4	4	-37.06	145.96	2025-02-03	85	VIIRS
5	5	7	5	5	-38.33	145.17	2025-01-28	60	Sentinel-2
6	6	8	6	6	-36.35	146.33	2025-02-10	91	MODIS
7	7	9	7	7	-37.55	143.84	2025-12-20	88	VIIRS
8	8	10	8	\N	-38.67	146.04	2025-01-05	55	Sentinel-2
9	9	2	9	2	-37.69	145.74	2025-02-14	97	MODIS
10	10	1	10	10	-37.8	144.95	2025-03-01	45	CFA Report
11	1	2	1	9	-37.66	145.4	2025-01-15	70	VIIRS
12	3	5	3	\N	-36.78	144.25	2025-02-03	82	MODIS
13	6	8	6	\N	-36.34	146.3	2025-02-10	76	Sentinel-2
14	9	2	9	1	-37.66	145.55	2025-02-14	93	MODIS
15	7	9	7	\N	-37.58	143.88	2025-12-20	65	CFA Report
\.


--
-- Data for Name: fire_incident_record; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.fire_incident_record (incident_id, location_id, time_id, original_latitude, original_longitude, record_type, source, satellite, instrument, acq_date, acq_time, brightness_ti4, brightness_ti5, frp, scan, track, confidence, daynight, version, ingested_at) FROM stdin;
\.


--
-- Data for Name: fire_occurrence; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.fire_occurrence (event_id, location_id, event_time, confidence, fire_brightness, fire_radiative_power, fire_occurred) FROM stdin;
\.


--
-- Data for Name: fuel_and_vegetation; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.fuel_and_vegetation (fuel_id, latitude, longitude, record_date, vegetation_class, dryness_index, soil_moisture) FROM stdin;
1	-37.68	145.73	2025-01-10	Wet Sclerophyll Forest	8.5	0.08
2	-37.75	145.14	2025-01-10	Dry Sclerophyll Forest	7.2	0.12
3	-36.76	144.28	2025-02-01	Grassland	9.1	0.05
4	-37.05	145.95	2025-02-01	Alpine Ash Forest	6.8	0.15
5	-38.34	145.18	2025-01-25	Heathland	7.9	0.1
6	-36.36	146.32	2025-02-08	Dry Sclerophyll Forest	8.8	0.06
7	-37.56	143.85	2025-12-18	Grassy Woodland	8	0.09
8	-38.68	146.05	2025-01-03	Wet Sclerophyll Forest	5.5	0.2
9	-37.68	145.73	2025-02-12	Wet Sclerophyll Forest	9	0.06
10	-37.81	144.96	2025-02-28	Urban Grassland	6	0.14
\.


--
-- Data for Name: infrastructure_asset; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.infrastructure_asset (asset_id, location_id, original_latitude, original_longitude, facility_name, risk_category, suburb) FROM stdin;
\.


--
-- Data for Name: location_registry; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.location_registry (location_id, grid_latitude, grid_longitude, region_name, grid_row, grid_col) FROM stdin;
\.


--
-- Data for Name: pipeline_run_log; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.pipeline_run_log (run_id, pipeline_name, started_at, finished_at, status, sources_attempted, sources_succeeded, rows_fetched, rows_inserted, rows_skipped, error_message) FROM stdin;
\.


--
-- Data for Name: time_registry; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.time_registry (time_id, datetime_record, season) FROM stdin;
\.


--
-- Data for Name: topography; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.topography (topo_id, latitude, longitude, elevation_meters, slope_angle) FROM stdin;
1	-37.81	144.96	31	2.5
2	-37.68	145.73	520	18.3
3	-37.75	145.14	120	8.7
4	-38.15	146.43	85	5.1
5	-36.76	144.28	225	12.4
6	-37.05	145.95	680	22.6
7	-38.34	145.18	45	3.2
8	-36.36	146.32	310	15.8
9	-37.56	143.85	440	19.1
10	-38.68	146.05	60	4.6
\.


--
-- Data for Name: topography_profile; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.topography_profile (topo_id, location_id, original_latitude, original_longitude, elevation_meters, slope_angle) FROM stdin;
\.


--
-- Data for Name: vegetation_condition; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.vegetation_condition (veg_condition_id, location_id, time_id, original_latitude, original_longitude, vegetation_class, dryness_index, soil_moisture, source_system) FROM stdin;
\.


--
-- Data for Name: vic_emercency_bushfire_incident_realtime; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.vic_emercency_bushfire_incident_realtime (id, feed_type, category1, category2, status, name, action, location, created, updated, size, source_org, source_title, latitude, longitude, location_id) FROM stdin;
\.


--
-- Data for Name: weather_conditions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.weather_conditions (weather_id, latitude, longitude, record_date, temperature_c, wind_speed_kmh, relative_humidity) FROM stdin;
1	-37.68	145.73	2025-01-15 14:00:00	42.3	65	8
2	-37.75	145.14	2025-01-15 13:30:00	39.8	48	12.5
3	-36.76	144.28	2025-02-03 15:00:00	44.1	72	6
4	-37.05	145.95	2025-02-03 14:00:00	38.5	55	10.2
5	-38.34	145.18	2025-01-28 12:00:00	36.2	40	18
6	-36.36	146.32	2025-02-10 14:30:00	41	68	7.5
7	-37.56	143.85	2025-12-20 13:00:00	40.7	58	9.8
8	-38.68	146.05	2025-01-05 11:00:00	33	30	22
9	-37.68	145.73	2025-02-14 15:00:00	43.6	80	5.5
10	-37.81	144.96	2025-03-01 14:00:00	37	35	15
\.


--
-- Data for Name: weather_observation; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.weather_observation (weather_id, location_id, time_id, original_latitude, original_longitude, temperature_c, wind_speed_kmh, relative_humidity, era5land_temperature_2m_c, era5_dewpoint_temperature_2m_c, era5_total_precipitation, era5_u_component_of_wind_10m, era5_v_component_of_wind_10m, era5land_surface_solar_radiation_downwards, era5land_skin_temperature_c) FROM stdin;
\.


--
-- Name: aspect_points_aspect_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.aspect_points_aspect_id_seq', 1, false);


--
-- Name: bushfire_extents_incident_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.bushfire_extents_incident_id_seq', 1, false);


--
-- Name: el_nino_enso_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.el_nino_enso_id_seq', 1, false);


--
-- Name: fire_incident_record_incident_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.fire_incident_record_incident_id_seq', 1, false);


--
-- Name: fire_occurrence_event_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.fire_occurrence_event_id_seq', 1, false);


--
-- Name: infrastructure_asset_asset_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.infrastructure_asset_asset_id_seq', 1, false);


--
-- Name: location_registry_location_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.location_registry_location_id_seq', 1, false);


--
-- Name: pipeline_run_log_run_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.pipeline_run_log_run_id_seq', 1, false);


--
-- Name: time_registry_time_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.time_registry_time_id_seq', 1, false);


--
-- Name: topography_profile_topo_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.topography_profile_topo_id_seq', 1, false);


--
-- Name: vegetation_condition_veg_condition_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.vegetation_condition_veg_condition_id_seq', 1, false);


--
-- Name: weather_observation_weather_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.weather_observation_weather_id_seq', 1, false);


--
-- Name: aspect_points aspect_points_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aspect_points
    ADD CONSTRAINT aspect_points_pkey PRIMARY KEY (aspect_id);


--
-- Name: at_risk_infrastructure at_risk_infrastructure_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.at_risk_infrastructure
    ADD CONSTRAINT at_risk_infrastructure_pkey PRIMARY KEY (facility_id);


--
-- Name: bushfire_extents bushfire_extents_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.bushfire_extents
    ADD CONSTRAINT bushfire_extents_pkey PRIMARY KEY (incident_id);


--
-- Name: cfa_district_registry cfa_district_registry_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.cfa_district_registry
    ADD CONSTRAINT cfa_district_registry_pkey PRIMARY KEY (district_no);


--
-- Name: el_nino el_nino_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.el_nino
    ADD CONSTRAINT el_nino_pkey PRIMARY KEY (enso_id);


--
-- Name: fire_events fire_events_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.fire_events
    ADD CONSTRAINT fire_events_pkey PRIMARY KEY (event_id);


--
-- Name: fire_incident_record fire_incident_record_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.fire_incident_record
    ADD CONSTRAINT fire_incident_record_pkey PRIMARY KEY (incident_id);


--
-- Name: fire_occurrence fire_occurrence_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.fire_occurrence
    ADD CONSTRAINT fire_occurrence_pkey PRIMARY KEY (event_id);


--
-- Name: fuel_and_vegetation fuel_and_vegetation_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.fuel_and_vegetation
    ADD CONSTRAINT fuel_and_vegetation_pkey PRIMARY KEY (fuel_id);


--
-- Name: infrastructure_asset infrastructure_asset_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.infrastructure_asset
    ADD CONSTRAINT infrastructure_asset_pkey PRIMARY KEY (asset_id);


--
-- Name: location_registry location_registry_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.location_registry
    ADD CONSTRAINT location_registry_pkey PRIMARY KEY (location_id);


--
-- Name: pipeline_run_log pipeline_run_log_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.pipeline_run_log
    ADD CONSTRAINT pipeline_run_log_pkey PRIMARY KEY (run_id);


--
-- Name: time_registry time_registry_datetime_record_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.time_registry
    ADD CONSTRAINT time_registry_datetime_record_key UNIQUE (datetime_record);


--
-- Name: time_registry time_registry_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.time_registry
    ADD CONSTRAINT time_registry_pkey PRIMARY KEY (time_id);


--
-- Name: topography topography_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.topography
    ADD CONSTRAINT topography_pkey PRIMARY KEY (topo_id);


--
-- Name: topography_profile topography_profile_location_id_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.topography_profile
    ADD CONSTRAINT topography_profile_location_id_key UNIQUE (location_id);


--
-- Name: topography_profile topography_profile_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.topography_profile
    ADD CONSTRAINT topography_profile_pkey PRIMARY KEY (topo_id);


--
-- Name: vegetation_condition vegetation_condition_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.vegetation_condition
    ADD CONSTRAINT vegetation_condition_pkey PRIMARY KEY (veg_condition_id);


--
-- Name: vic_emercency_bushfire_incident_realtime vic_emercency_bushfire_incident_realtime_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.vic_emercency_bushfire_incident_realtime
    ADD CONSTRAINT vic_emercency_bushfire_incident_realtime_pkey PRIMARY KEY (id);


--
-- Name: weather_conditions weather_conditions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.weather_conditions
    ADD CONSTRAINT weather_conditions_pkey PRIMARY KEY (weather_id);


--
-- Name: weather_observation weather_observation_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.weather_observation
    ADD CONSTRAINT weather_observation_pkey PRIMARY KEY (weather_id);


--
-- Name: fire_events fire_events_facility_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.fire_events
    ADD CONSTRAINT fire_events_facility_id_fkey FOREIGN KEY (facility_id) REFERENCES public.at_risk_infrastructure(facility_id);


--
-- Name: fire_events fire_events_fuel_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.fire_events
    ADD CONSTRAINT fire_events_fuel_id_fkey FOREIGN KEY (fuel_id) REFERENCES public.fuel_and_vegetation(fuel_id);


--
-- Name: fire_events fire_events_topo_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.fire_events
    ADD CONSTRAINT fire_events_topo_id_fkey FOREIGN KEY (topo_id) REFERENCES public.topography(topo_id);


--
-- Name: fire_events fire_events_weather_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.fire_events
    ADD CONSTRAINT fire_events_weather_id_fkey FOREIGN KEY (weather_id) REFERENCES public.weather_conditions(weather_id);


--
-- Name: fire_incident_record fire_incident_record_location_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.fire_incident_record
    ADD CONSTRAINT fire_incident_record_location_id_fkey FOREIGN KEY (location_id) REFERENCES public.location_registry(location_id);


--
-- Name: fire_incident_record fire_incident_record_time_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.fire_incident_record
    ADD CONSTRAINT fire_incident_record_time_id_fkey FOREIGN KEY (time_id) REFERENCES public.time_registry(time_id);


--
-- PostgreSQL database dump complete
--

\unrestrict EaAAgHo7eLMVHzEcS7HExtAhsWVjfeuRfMcfBIlTneZDthzyTHGcxdKSGouWbdc

