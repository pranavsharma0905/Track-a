-- Monthly range partitioning of claims_history, demonstrated on three months.
--
-- Run from the project root:
--   docker exec -i claims_db psql -U claims_user -d claims_db < database/partitioning_demo.sql
--
-- Everything happens in one transaction that is rolled back, so the database is
-- left unchanged. To keep the tables, change ROLLBACK at the end to COMMIT.

\set ON_ERROR_STOP on
\pset footer off
BEGIN;
CREATE SCHEMA partitioning_demo;
SET LOCAL search_path = partitioning_demo, public;

-- (a) A partitioned version of claims_history.
-- PostgreSQL requires the partition key in every primary key, so it is (id, date).
CREATE TABLE claims_history_part (
    id INTEGER NOT NULL,
    employee_id INTEGER NOT NULL REFERENCES public.employees(id),
    date DATE NOT NULL,
    vendor VARCHAR(100) NOT NULL,
    bill_number VARCHAR(50) NOT NULL,
    amount DECIMAL(10,2) NOT NULL CHECK (amount > 0),
    category VARCHAR(20) NOT NULL CHECK (category IN ('meal', 'cab', 'hotel', 'train', 'health')),
    PRIMARY KEY (id, date)
) PARTITION BY RANGE (date);

-- (b) Three monthly partitions. The upper bound is not included.
CREATE TABLE claims_history_2026_09 PARTITION OF claims_history_part
    FOR VALUES FROM ('2026-09-01') TO ('2026-10-01');
CREATE TABLE claims_history_2026_10 PARTITION OF claims_history_part
    FOR VALUES FROM ('2026-10-01') TO ('2026-11-01');
CREATE TABLE claims_history_2026_11 PARTITION OF claims_history_part
    FOR VALUES FROM ('2026-11-01') TO ('2026-12-01');

-- An index on the parent is created on every partition.
CREATE INDEX ON claims_history_part (employee_id, date);

-- (c) Copy September to November 2026. PostgreSQL routes each row to its partition.
INSERT INTO claims_history_part
SELECT id, employee_id, date, vendor, bill_number, amount, category
FROM public.claims_history
WHERE date >= '2026-09-01' AND date < '2026-12-01';

ANALYZE claims_history_part;

\echo
\echo '=== Rows per partition ==='
SELECT tableoid::regclass AS partition, COUNT(*) AS rows
FROM claims_history_part GROUP BY 1 ORDER BY 1;

-- (d) Partition pruning.
\echo '=== 1. Monthly report, pruning on: reads only the November partition ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT category, SUM(amount) FROM claims_history_part
WHERE date >= '2026-11-01' AND date < '2026-12-01'
GROUP BY category;

\echo '=== 2. Same report, pruning off: reads all three partitions ==='
SET LOCAL enable_partition_pruning = off;
EXPLAIN (ANALYZE, BUFFERS)
SELECT category, SUM(amount) FROM claims_history_part
WHERE date >= '2026-11-01' AND date < '2026-12-01'
GROUP BY category;
SET LOCAL enable_partition_pruning = on;

\echo '=== 3. Bill lookup by id without a date: cannot prune, searches every partition ==='
SELECT MIN(id) AS claim_id FROM claims_history_part WHERE date = '2026-11-25' \gset
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM claims_history_part WHERE id = :claim_id;

-- (e) What changes with partitioning
--
-- Faster:
--   * Reports over a date range, such as monthly totals: only matching months are read.
--   * Deleting old data: dropping a partition replaces a DELETE of many rows.
--   * VACUUM and index rebuilds: one month at a time instead of the whole table.
--
-- About the same:
--   * One employee on one day: idx_history_employee_date already finds it directly.
--     Pruning helps only by keeping the index that is searched small.
--
-- Slower:
--   * Queries without a date, such as finding a claim by id or listing everything an
--     employee ever claimed: every partition's index is searched (query 3).
--   * Planning, which takes longer as the number of partitions grows.
--
-- Also lost: a unique constraint must include date, so id alone can no longer be
-- guaranteed unique across partitions.

ROLLBACK;
