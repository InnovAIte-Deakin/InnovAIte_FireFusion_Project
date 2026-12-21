-- Find fire records that came from the old sample-data fallback.
--
-- Before this fix, if every NASA FIRMS source failed, extract_firms.py loaded
-- 40 generated detections as if they were real (record_type 'ACTIVE',
-- source 'NASA_FIRMS'). Those runs are marked in Pipeline_Run_Log with
-- sources_succeeded = 'SAMPLE_DATA' (e.g. the 7 Dec 2026 run).
--
-- A record belongs to such a run if it was ingested while that run was going.
-- Step 1 only reads. Check the count before doing step 2.

-- Step 1: which runs, and how many records each one added
SELECT l.run_id, l.started_at, l.finished_at, l.rows_inserted,
       COUNT(r.incident_id) AS records_found
FROM Pipeline_Run_Log l
LEFT JOIN Fire_Incident_Record r
       ON r.ingested_at BETWEEN l.started_at AND COALESCE(l.finished_at, l.started_at + INTERVAL '1 hour')
      AND r.source = 'NASA_FIRMS'
      AND r.record_type = 'ACTIVE'
WHERE l.pipeline_name = 'firms_active_fire'
  AND l.sources_succeeded = 'SAMPLE_DATA'
GROUP BY l.run_id, l.started_at, l.finished_at, l.rows_inserted
ORDER BY l.started_at;

-- Step 2 (only after step 1's records_found matches rows_inserted):
-- BEGIN;
-- DELETE FROM Fire_Incident_Record r
-- USING Pipeline_Run_Log l
-- WHERE l.pipeline_name = 'firms_active_fire'
--   AND l.sources_succeeded = 'SAMPLE_DATA'
--   AND r.source = 'NASA_FIRMS'
--   AND r.record_type = 'ACTIVE'
--   AND r.ingested_at BETWEEN l.started_at AND COALESCE(l.finished_at, l.started_at + INTERVAL '1 hour');
-- -- check the number of rows deleted matches, then:
-- COMMIT;   -- or ROLLBACK;
