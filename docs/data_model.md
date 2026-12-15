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
