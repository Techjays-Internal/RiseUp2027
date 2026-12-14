-- M13 additions (demo orchestrator). Forward-only; never edit once merged.

-- A demo job's result payload (instrument: diff, endpoints, coverage; run: sessions, findings;
-- all: per-target summary) and its parent "run all" job.
ALTER TABLE demo_jobs ADD COLUMN IF NOT EXISTS result JSON;
ALTER TABLE demo_jobs ADD COLUMN IF NOT EXISTS parent_id VARCHAR;
