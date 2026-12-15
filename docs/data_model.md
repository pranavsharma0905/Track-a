# Data model

PostgreSQL 16 with six tables. Five are defined in [database/schema.sql](../database/schema.sql). The server adds `audit_log` and the `decisions.decided_by` column at startup from [database/migrations](../database/migrations/001_audit_log.sql).

```mermaid
erDiagram
  employees ||--o{ bills : submits
  employees ||--o{ claims_history : has
  bills ||--o| decisions : receives
  policy_rules {
    int rule_number UK
    varchar category
    text rule_text
    decimal l1_limit
    decimal l2_limit
    decimal l3_limit
  }
  employees {
    int id PK
    varchar name
    varchar email UK
    varchar grade
    varchar department
  }
  bills {
    int id PK
    int employee_id FK
    varchar vendor
    varchar bill_number
    date date
    decimal amount
    varchar category
    varchar gst_number
    text trip_purpose
    varchar travel_dates
    text raw_text
    timestamp created_at
  }
  decisions {
    int id PK
    int bill_id FK
    varchar decision
    int rule_number
    text reason
    varchar decided_by
    timestamp created_at
  }
  audit_log {
    int id PK
    int claim_id
    varchar employee_name
    varchar vendor
    varchar bill_number
    decimal amount
    varchar decided_by
    varchar previous_decision
    varchar decision
    int rule_number
    text reason
    timestamptz created_at
  }
  claims_history {
    int id PK
    int employee_id FK
    date date
    varchar vendor
    varchar bill_number
    decimal amount
    varchar category
  }
```

| Table | Rows after setup | Purpose |
|---|---:|---|
| `employees` | 15 | Who can claim, and their grade (7 L1, 5 L2, 3 L3) |
| `policy_rules` | 12 | Rules and their limits per grade |
| `bills` | 0 | One row per submitted bill |
| `decisions` | 0 | The latest decision for each bill |
| `audit_log` | 0 | Every decision ever saved, including replaced ones |
| `claims_history` | 50,000 | Synthetic past claims, used only for the query plans below |

## Design choices

- **The database enforces validity.** Check constraints limit grades, categories and decisions to known values and require positive amounts.
- **Duplicates are blocked by a unique constraint** on `(vendor, bill_number, date, amount)`, so two identical bills cannot both be saved, even if they arrive together.
- **One decision per bill.** `decisions.bill_id` is unique. A resubmission or a finance review replaces the earlier decision, and `audit_log` keeps both.
- **The audit log stands alone.** It copies the claim details and has no foreign key, so it stays readable after claims are cleared.
- **Limits are data.** The rule engine reads grade limits from `policy_rules` for every claim.
- **Money is `DECIMAL(10,2)`,** which avoids floating-point rounding.

## Cross-claim totals

Caps apply to totals across bills, which SQL window functions calculate. This is the query in [backend/main.py](../backend/main.py):

```sql
SELECT daily_total, monthly_total
FROM (
    SELECT b.id,
           SUM(b.amount) OVER (PARTITION BY b.employee_id, b.date) AS daily_total,
           SUM(b.amount) OVER (PARTITION BY b.employee_id, date_trunc('month', b.date)) AS monthly_total
    FROM bills b
    LEFT JOIN decisions d ON d.bill_id = b.id
    WHERE b.employee_id = %(employee_id)s
      AND b.category = %(category)s
      AND b.date >= date_trunc('month', %(date)s::date)
      AND b.date < date_trunc('month', %(date)s::date) + INTERVAL '1 month'
      AND (d.decision = 'approve' OR b.id = %(bill_id)s)
) totals
WHERE id = %(bill_id)s
```

Only approved claims and the claim being checked are counted.

## Indexes

| Index | Columns | Used for |
|---|---|---|
| `idx_history_employee_date` | `claims_history(employee_id, date)` | One employee's claims on one day |
| `idx_bills_employee_date` | `bills(employee_id, date)` | Daily and monthly totals |
| `unique_bill` (from the constraint) | `bills(vendor, bill_number, date, amount)` | Blocking duplicates |

| Query on 50,000 rows | Without index | With index | Pages read |
|---|---:|---:|---:|
| Daily meal total on `claims_history` | 5.904 ms | 0.043 ms | 528 → 6 |
| Cap totals on `bills` | 6.918 ms | 0.750 ms | 777 → 322 |

These are single runs with the data already in memory, on PostgreSQL 16.16 in Docker. Times vary between runs; the plan and the number of pages read are the more reliable comparison. Measurements were made on a separate copy of the database.

### idx_history_employee_date, before and after

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT employee_id, date,
       SUM(amount) OVER (PARTITION BY employee_id, date) AS daily_total
FROM claims_history
WHERE employee_id = 1 AND date = '2026-11-25' AND category = 'meal';
```

**Before** (`DROP INDEX idx_history_employee_date`): PostgreSQL reads the whole table and discards 49,999 of 50,000 rows.

```
 WindowAgg  (cost=0.00..1403.04 rows=2 width=40) (actual time=5.882..5.885 rows=1 loops=1)
   Buffers: shared hit=528
   ->  Seq Scan on claims_history  (cost=0.00..1403.00 rows=2 width=14) (actual time=5.681..5.868 rows=1 loops=1)
         Filter: ((employee_id = 1) AND (date = '2026-11-25'::date) AND ((category)::text = 'meal'::text))
         Rows Removed by Filter: 49999
         Buffers: shared hit=528
 Planning:
   Buffers: shared hit=25
 Planning Time: 0.139 ms
 Execution Time: 5.904 ms
```

**After** (`CREATE INDEX idx_history_employee_date ON claims_history(employee_id, date)`): the index finds the employee's 4 claims for that day, and 3 are discarded because they are not meals.

```
 WindowAgg  (cost=4.34..23.00 rows=2 width=40) (actual time=0.022..0.023 rows=1 loops=1)
   Buffers: shared hit=6
   ->  Bitmap Heap Scan on claims_history  (cost=4.34..22.97 rows=2 width=14) (actual time=0.016..0.017 rows=1 loops=1)
         Recheck Cond: ((employee_id = 1) AND (date = '2026-11-25'::date))
         Filter: ((category)::text = 'meal'::text)
         Rows Removed by Filter: 3
         Heap Blocks: exact=4
         Buffers: shared hit=6
         ->  Bitmap Index Scan on idx_history_employee_date  (cost=0.00..4.34 rows=5 width=0) (actual time=0.008..0.008 rows=4 loops=1)
               Index Cond: ((employee_id = 1) AND (date = '2026-11-25'::date))
               Buffers: shared hit=2
 Planning Time: 0.063 ms
 Execution Time: 0.043 ms
```

The index takes 608 kB; the table takes 4,224 kB.

### idx_bills_employee_date, before and after

`bills` is too small in normal use for an index to matter, so this test copied the 50,000 history rows into `bills` and marked them approved. It ran the totals query above for employee 1, meals, November 2026. Only the step that reads `bills` changes, so only that part of each plan is shown.

**Before:**

```
 ->  Seq Scan on bills b  (cost=0.00..2216.00 rows=59 width=18) (actual time=0.115..6.399 rows=62 loops=1)
       Rows Removed by Filter: 49938
       Buffers: shared hit=591
 ...
 Execution Time: 6.918 ms
```

**After:**

```
 ->  Bitmap Heap Scan on bills b  (cost=6.19..355.65 rows=59 width=18) (actual time=0.050..0.285 rows=62 loops=1)
       Filter: ((category)::text = 'meal'::text)
       Rows Removed by Filter: 89
       Heap Blocks: exact=133
       Buffers: shared hit=136
       ->  Bitmap Index Scan on idx_bills_employee_date  (cost=0.00..6.18 rows=150 width=0) (actual time=0.028..0.029 rows=151 loops=1)
             Buffers: shared hit=3
 ...
 Execution Time: 0.750 ms
```

### Duplicate lookup

Before saving a bill, the application looks for the same bill in any letter case, using `lower(vendor)` and `lower(bill_number)`. The `unique_bill` index stores the original case, so this lookup cannot use it. On the same 50,000 rows it took 0.503 ms and read 155 pages, against 0.031 ms and 4 pages for an exact-case lookup through `unique_bill`.

That is fast enough at this size. With many more bills, an index on `(lower(vendor), lower(bill_number), date, amount)` would help.

## Partitioning claims_history at 50 million rows

This is a design, not something the application uses. At 50,000 rows the index is enough. [database/partitioning_demo.sql](../database/partitioning_demo.sql) demonstrates it on three months of data.

### Design

**Range partitioning by month on `date`.** Claims arrive in date order, reports and caps cover a day or a month, and old data is removed by age. A month matches all three.

Scaling up today's sizes in proportion, 50 million rows would take about:

| | 50,000 rows (measured) | 50 million rows (estimate) | One month of 23 (estimate) |
|---|---:|---:|---:|
| Rows | 50,000 | 50,000,000 | 2.2 million |
| Table | 4.1 MB | 4.1 GB | 180 MB |
| `(employee_id, date)` index | 0.6 MB | 0.6 GB | 26 MB |

Recent months hold most of the activity, so the partitions and indexes in use fit easily in memory.

| Alternative | Why not |
|---|---|
| By day | About 700 partitions for the same data, which slows planning for little gain |
| By year | Partitions of about 26 million rows, so pruning saves less |
| By `employee_id` | Monthly reports would read every partition, and old data could not be dropped |

```sql
CREATE TABLE claims_history_part (
    id INTEGER NOT NULL,
    date DATE NOT NULL,
    -- other columns as in claims_history
    PRIMARY KEY (id, date)
) PARTITION BY RANGE (date);

CREATE TABLE claims_history_2026_11 PARTITION OF claims_history_part
    FOR VALUES FROM ('2026-11-01') TO ('2026-12-01');

CREATE INDEX ON claims_history_part (employee_id, date);
```

### Running it

- **New months:** a scheduled job creates partitions a few months ahead. An insert fails if its month has no partition.
- **Old months:** `ALTER TABLE ... DETACH PARTITION ... CONCURRENTLY`, then archive or drop the table.
- **Moving the existing table:** create the partitioned table, copy one month at a time, then copy the latest rows and swap the names in a short transaction.

### Partition pruning

The demo copies September to November 2026 into three partitions of 2,180, 2,185 and 2,107 rows. To run it:

```bash
docker exec -i claims_db psql -U claims_user -d claims_db < database/partitioning_demo.sql
```

It rolls back at the end, so the database is not changed.

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT category, SUM(amount) FROM claims_history_part
WHERE date >= '2026-11-01' AND date < '2026-12-01'
GROUP BY category;
```

| November report | Partitions read | Pages read | Time |
|---|---:|---:|---:|
| Pruning on | 1 | 21 | 1.5 ms |
| Pruning off | 3 | 33 | 2.0 ms |

**Pruning on.** Only `claims_history_2026_11` appears in the plan. The other two partitions are never opened.

```
 HashAggregate  (cost=63.14..63.20 rows=5 width=37) (actual time=1.503..1.506 rows=5 loops=1)
   Group Key: claims_history_part.category
   Batches: 1  Memory Usage: 24kB
   Buffers: shared hit=21
   ->  Seq Scan on claims_history_2026_11 claims_history_part  (cost=0.00..52.61 rows=2107 width=11) (actual time=0.008..0.637 rows=2107 loops=1)
         Filter: ((date >= '2026-11-01'::date) AND (date < '2026-12-01'::date))
         Buffers: shared hit=21
 Planning:
   Buffers: shared hit=61
 Planning Time: 0.272 ms
 Execution Time: 1.524 ms
```

**Pruning off** (`SET enable_partition_pruning = off`). All three partitions are read, and September and October return no rows.

```
 HashAggregate  (cost=181.92..181.99 rows=5 width=37) (actual time=1.931..1.935 rows=5 loops=1)
   Group Key: claims_history_part.category
   Batches: 1  Memory Usage: 24kB
   Buffers: shared hit=33
   ->  Append  (cost=0.28..171.38 rows=2109 width=11) (actual time=0.096..1.038 rows=2107 loops=1)
         Buffers: shared hit=33
         ->  Index Scan using claims_history_2026_09_employee_id_date_idx on claims_history_2026_09 claims_history_part_1  (cost=0.28..54.09 rows=1 width=11) (actual time=0.044..0.044 rows=0 loops=1)
               Index Cond: ((date >= '2026-11-01'::date) AND (date < '2026-12-01'::date))
               Buffers: shared hit=6
         ->  Index Scan using claims_history_2026_10_employee_id_date_idx on claims_history_2026_10 claims_history_part_2  (cost=0.28..54.14 rows=1 width=11) (actual time=0.040..0.040 rows=0 loops=1)
               Index Cond: ((date >= '2026-11-01'::date) AND (date < '2026-12-01'::date))
               Buffers: shared hit=6
         ->  Seq Scan on claims_history_2026_11 claims_history_part_3  (cost=0.00..52.61 rows=2107 width=11) (actual time=0.011..0.736 rows=2107 loops=1)
               Filter: ((date >= '2026-11-01'::date) AND (date < '2026-12-01'::date))
               Buffers: shared hit=21
 Planning:
   Buffers: shared hit=30
 Planning Time: 0.386 ms
 Execution Time: 1.974 ms
```

The time difference is small because each partition is small. The number of partitions read is the point: with 23 months of data it would be 1 instead of 23.

### What speeds up and what slows down

| Query or task | Effect | Why |
|---|---|---|
| Reports over a date range | Faster | Only matching months are read |
| Removing old data | Much faster | Dropping a partition replaces a large `DELETE` |
| `VACUUM` and index rebuilds | Faster per run | They work on one month at a time |
| One employee on one day | About the same | `idx_history_employee_date` already finds the rows directly |
| Lookup by `id` without a date | Slower | Every partition's index is searched |
| An employee's full history | Slower | Every partition's index is searched |
| Query planning | Slower | It grows with the number of partitions |

The lookup by `id` shows the cost. It has no date, so all three partitions are searched to find one row:

```
 Append  (cost=0.28..24.91 rows=3 width=45) (actual time=0.013..0.014 rows=1 loops=1)
   Buffers: shared hit=7
   ->  Index Scan using claims_history_2026_09_pkey on claims_history_2026_09 claims_history_part_1  (cost=0.28..8.30 rows=1 width=45) (actual time=0.006..0.006 rows=0 loops=1)
         Index Cond: (id = 92)
         Buffers: shared hit=2
   ->  Index Scan using claims_history_2026_10_pkey on claims_history_2026_10 claims_history_part_2  (cost=0.28..8.30 rows=1 width=45) (actual time=0.003..0.003 rows=0 loops=1)
         Index Cond: (id = 92)
         Buffers: shared hit=2
   ->  Index Scan using claims_history_2026_11_pkey on claims_history_2026_11 claims_history_part_3  (cost=0.28..8.30 rows=1 width=45) (actual time=0.003..0.004 rows=1 loops=1)
         Index Cond: (id = 92)
         Buffers: shared hit=3
 Planning:
   Buffers: shared hit=18
 Planning Time: 0.221 ms
 Execution Time: 0.028 ms
```

**Uniqueness is also weaker.** PostgreSQL requires the partition key in every unique constraint, so the primary key becomes `(id, date)` and `id` alone is no longer guaranteed to be unique. A duplicate check on `(vendor, bill_number, date, amount)` would still work, because it includes `date`.
