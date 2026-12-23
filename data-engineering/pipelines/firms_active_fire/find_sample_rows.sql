-- Find fire records that came from the old sample-data fallback.
--
-- Before #322, if every NASA FIRMS source failed, extract_firms.py loaded
-- 40 generated detections as if they were real (record_type 'ACTIVE',
-- source 'NASA_FIRMS'). Those runs are marked in Pipeline_Run_Log with
-- sources_succeeded = 'SAMPLE_DATA' (e.g. the 7 Dec 2026 run).
--
-- The run's time window only finds CANDIDATES: another run could overlap it.
-- Each row is then checked on its own. The generator wrote confidence as the
-- full words 'low' / 'nominal' / 'high', which real FIRMS never does (VIIRS
-- uses 'l' / 'n' / 'h', MODIS uses 0-100). Steps 1 and 2 only read.

-- Step 1: which sample runs there were, and how many candidates each has
SELECT l.run_id, l.started_at, l.finished_at, l.rows_inserted,
       COUNT(r.incident_id) AS candidates,
       COUNT(r.incident_id) FILTER (WHERE r.confidence IN ('low', 'nominal', 'high')) AS look_generated
FROM Pipeline_Run_Log l
LEFT JOIN Fire_Incident_Record r
       ON r.ingested_at BETWEEN l.started_at AND COALESCE(l.finished_at, l.started_at + INTERVAL '1 hour')
      AND r.source = 'NASA_FIRMS'
      AND r.record_type = 'ACTIVE'
WHERE l.pipeline_name = 'firms_active_fire'
  AND l.sources_succeeded = 'SAMPLE_DATA'
GROUP BY l.run_id, l.started_at, l.finished_at, l.rows_inserted
ORDER BY l.started_at;

-- Step 2: look at every candidate row before removing anything.
-- looks_generated = false means it may be real: leave it alone.
SELECT l.run_id, r.incident_id, r.ingested_at, r.acq_date, r.acq_time,
       r.original_latitude, r.original_longitude, r.satellite, r.instrument,
       r.confidence, r.version,
       r.confidence IN ('low', 'nominal', 'high') AS looks_generated
FROM Pipeline_Run_Log l
JOIN Fire_Incident_Record r
  ON r.ingested_at BETWEEN l.started_at AND COALESCE(l.finished_at, l.started_at + INTERVAL '1 hour')
 AND r.source = 'NASA_FIRMS'
 AND r.record_type = 'ACTIVE'
WHERE l.pipeline_name = 'firms_active_fire'
  AND l.sources_succeeded = 'SAMPLE_DATA'
ORDER BY l.run_id, r.incident_id;

-- Step 3 (only after checking step 2): removes only rows that are inside a
-- sample run's window AND look generated. Needs write access.
-- BEGIN;
-- DELETE FROM Fire_Incident_Record r
-- USING Pipeline_Run_Log l
-- WHERE l.pipeline_name = 'firms_active_fire'
--   AND l.sources_succeeded = 'SAMPLE_DATA'
--   AND r.source = 'NASA_FIRMS'
--   AND r.record_type = 'ACTIVE'
--   AND r.confidence IN ('low', 'nominal', 'high')
--   AND r.ingested_at BETWEEN l.started_at AND COALESCE(l.finished_at, l.started_at + INTERVAL '1 hour');
-- -- the number deleted should match step 1's look_generated total, then:
-- COMMIT;   -- or ROLLBACK;
