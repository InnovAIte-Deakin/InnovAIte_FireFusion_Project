--
-- PostgreSQL database dump
--

\restrict qmLyqKOaSxRjTLWGn8V1IW0pi2YLOAvHo9mQ8kgak4sUA04drkD8Bz06otADgdl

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
-- Name: at_risk_infrastructure at_risk_infrastructure_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.at_risk_infrastructure
    ADD CONSTRAINT at_risk_infrastructure_pkey PRIMARY KEY (facility_id);


--
-- Name: fire_events fire_events_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.fire_events
    ADD CONSTRAINT fire_events_pkey PRIMARY KEY (event_id);


--
-- Name: fuel_and_vegetation fuel_and_vegetation_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.fuel_and_vegetation
    ADD CONSTRAINT fuel_and_vegetation_pkey PRIMARY KEY (fuel_id);


--
-- Name: topography topography_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.topography
    ADD CONSTRAINT topography_pkey PRIMARY KEY (topo_id);


--
-- Name: weather_conditions weather_conditions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.weather_conditions
    ADD CONSTRAINT weather_conditions_pkey PRIMARY KEY (weather_id);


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
-- PostgreSQL database dump complete
--

\unrestrict qmLyqKOaSxRjTLWGn8V1IW0pi2YLOAvHo9mQ8kgak4sUA04drkD8Bz06otADgdl

