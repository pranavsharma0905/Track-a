# Expense Claim Checker

> ValueHealth AI — Track A | AI/ML Intern Hiring Hackathon

**Status:** Proposed design, not an implemented application. Commands, results and deployment details must be verified and filled in during the hackathon.

## Business requirements

Automate manual expense review for meals, cabs, hotels, train travel and health expenses. Extract receipt details, check numbered reimbursement policies (grade-specific limits for L1/L2/L3 employees), detect duplicates and cumulative violations, and recommend APPROVE, REJECT or NEEDS_MORE_INFO with evidence and a rule citation. No payment processing is in scope.

## Employee grades

| Grade | Label | Count | Description |
|---|---|---|---|
| L1 | Fresher / Intern | 7 | Lowest reimbursement limits |
| L2 | Mid-level | 5 | Standard limits |
| L3 | Senior | 3 | Highest limits, fewer approval requirements |

## Policy rules (grade-specific)

| # | Rule | L1 limit | L2 limit | L3 limit |
|---|------|----------|----------|----------|
| 1 | Meal daily cap per employee | ₹500 | ₹800 | ₹1,500 |
| 2 | Cabs — time restriction | After 9 PM or airport only | After 9 PM or airport only | Anytime |
| 3 | Cab daily cap per employee | ₹800 | ₹1,500 | ₹3,000 |
| 4 | Hotel per night cap | ₹2,000 | ₹4,000 | ₹8,000 |
| 5 | Hotel above cap needs prior approval | Yes | Yes | No |
| 6 | Train class allowed | Sleeper only | 2nd AC | 1st AC |
| 7 | GST required on bills above ₹500 | All grades | All grades | All grades |
| 8 | No alcohol reimbursement | All grades | All grades | All grades |
| 9 | Duplicate bills rejected (same vendor, bill number, date, amount) | All grades | All grades | All grades |
| 10 | Bills older than 30 days from submission rejected | All grades | All grades | All grades |
| 11 | Health/medical expense cap per month | ₹1,000 | ₹3,000 | ₹10,000 |
| 12 | Max trip duration without approval | 2 days | 5 days | 10 days |

Rules are stored in `policy.md` (2-page document with numbered rules) and in the `policy_rules` database table. The LLM reads the policy document to make decisions and cites the rule number. At kickoff, 2–3 new rules will be announced and added.

## Proposed technology stack

| Layer | Technology |
|---|---|
| Frontend | Single HTML file with Tailwind CSS (CDN), Alpine.js, animated gradient borders |
| Backend | Python 3.10+, FastAPI, Pydantic |
| Database | PostgreSQL (via Docker Compose) |
| LLM | Groq API (Llama 3.3 70B) — free tier, OpenAI-compatible |
| Documents | Text-based bill parsing via LLM |
| Rules | Python and parameterized SQL |
| Packaging | Docker Compose |
| Testing | Pytest |
| CI | GitHub |
| Development assistant | Claude Code with Superpowers plugin |

Modular monolith; no Redis, Kafka, Kubernetes or microservices. Synchronous processing. Deployment on Render/Railway free tier is optional.

## Architecture

```mermaid
flowchart TD
  U[User] --> UI[Tailwind + Alpine.js UI]
  UI --> API[FastAPI]
  API --> X[LLM bill extraction via Groq]
  X --> V[Pydantic validation]
  V --> DC[Duplicate check — unique index]
  DC --> CC[Cross-claim SQL aggregation]
  CC --> RE[Policy rule engine]
  RE --> D[Decision: approve / reject / needs_more_info]
  D --> DB[(PostgreSQL)]
  API --> DB
```

AI extracts structured data from bills and checks against policy rules. SQL computes cross-claim totals (daily caps via window functions). Python applies deterministic rules. Each decision stores the rule number, reason and evidence.

## Data model

### Table: `employees` — 15 rows, 5 columns

| Column | Type | Notes |
|---|---|---|
| id | SERIAL | Primary key |
| name | VARCHAR(100) | Employee name |
| email | VARCHAR(100) | Unique |
| grade | VARCHAR(2) | L1, L2 or L3 |
| department | VARCHAR(50) | Engineering, Sales, etc. |

### Table: `bills` — 100 rows, 12 columns

| Column | Type | Notes |
|---|---|---|
| id | SERIAL | Primary key |
| employee_id | INTEGER | FK → employees |
| vendor | VARCHAR(100) | Vendor name |
| bill_number | VARCHAR(50) | Invoice number |
| date | DATE | Bill date |
| amount | DECIMAL(10,2) | Bill amount in ₹ |
| category | VARCHAR(20) | meal / cab / hotel / train / health |
| gst_number | VARCHAR(20) | Nullable — may be missing |
| trip_purpose | TEXT | Reason for expense |
| travel_dates | VARCHAR(50) | Date range of trip |
| raw_text | TEXT | Full extracted bill text |
| created_at | TIMESTAMP | Auto-generated |

**Unique constraint:** `(vendor, bill_number, date, amount)` — duplicate detection enforced at database level.

### Table: `decisions` — 100 rows, 6 columns

| Column | Type | Notes |
|---|---|---|
| id | SERIAL | Primary key |
| bill_id | INTEGER | FK → bills, unique |
| decision | VARCHAR(20) | approve / reject / needs_more_info |
| rule_number | INTEGER | Which policy rule was applied |
| reason | TEXT | One-line explanation |
| created_at | TIMESTAMP | Auto-generated |

### Table: `policy_rules` — 12 rows, 7 columns

| Column | Type | Notes |
|---|---|---|
| id | SERIAL | Primary key |
| rule_number | INTEGER | Unique, numbered |
| category | VARCHAR(20) | meal / cab / hotel / train / health / all |
| rule_text | TEXT | Human-readable rule description |
| l1_limit | DECIMAL(10,2) | Limit for L1 grade (nullable) |
| l2_limit | DECIMAL(10,2) | Limit for L2 grade (nullable) |
| l3_limit | DECIMAL(10,2) | Limit for L3 grade (nullable) |

### Table: `claims_history` — 50,000 rows, 7 columns

| Column | Type | Notes |
|---|---|---|
| id | SERIAL | Primary key |
| employee_id | INTEGER | FK → employees |
| date | DATE | Claim date |
| vendor | VARCHAR(100) | Vendor name |
| bill_number | VARCHAR(50) | Invoice number |
| amount | DECIMAL(10,2) | Amount in ₹ |
| category | VARCHAR(20) | meal / cab / hotel / train / health |

Generated by a seeded Python script. Exists for indexing and query plan demonstration.

### Database summary

| Table | Columns | Rows | Purpose |
|---|---|---|---|
| employees | 5 | 15 | Who submits claims (7 L1 + 5 L2 + 3 L3) |
| bills | 12 | 100 | Synthetic claims to process |
| decisions | 6 | 100 | One decision per bill |
| policy_rules | 7 | 12 | Grade-specific numbered rules |
| claims_history | 7 | 50,000 | For indexing / query plan demo |
| **Total** | **37** | **~50,227** | |

### Indexes (with EXPLAIN ANALYZE before/after)

1. `idx_bills_employee_date` on `bills(employee_id, date)` — daily cap calculation
2. `idx_bills_duplicate` UNIQUE on `bills(vendor, bill_number, date, amount)` — duplicate detection
3. `idx_history_employee_date` on `claims_history(employee_id, date)` — query plan demo on 50K rows

### Cross-claim SQL (window functions, not Python loops)

```sql
-- Daily meal total per employee (required by judges)
SELECT employee_id, date,
       SUM(amount) OVER (PARTITION BY employee_id, date) AS daily_total
FROM bills
WHERE category = 'meal';
```

## Data and evaluation

- Generate 100 realistic synthetic claims across 5 categories, 15 employees, 3 grades. Include messy cases: missing GST, unclear totals, duplicates, cumulative cap violations, grade-based edge cases.
- Write a 2-page numbered policy document (`policy.md`) with 12 grade-specific rules.
- Generate 50,000 seeded historical records for the claims_history table.
- Split: ~70 dev claims + ~30 sealed test claims. Seal the test set before any tuning; commit split script and seed.
- Compare decision accuracy against a simple baseline (per-claim rule checker without cross-claim history).
- Report accuracy, rule citation correctness, confusion matrix and error analysis.
- At kickoff, add 2–3 new policy rules and one data-layer change; re-evaluate without tuning on sealed set.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /claims/check | Submit a bill for automated checking |
| GET | /claims | List all processed claims |
| GET | /claims/{id} | Get claim details and decision |
| GET | /policies | List all policy rules |
| GET | /health | Health check |
| GET | /version | Commit SHA and model version |

FastAPI with OpenAPI docs at `/docs`. Parameterized queries. No credentials in repo.

## Repository layout

```text
expense-claim-checker/
├── README.md
├── CLAUDE.md
├── policy.md                # 2-page numbered reimbursement policy
├── backend/
│   ├── main.py              # FastAPI app
│   ├── extraction.py        # LLM bill extraction via Groq
│   ├── rules.py             # Policy rule engine
│   ├── database.py          # PostgreSQL connection and queries
│   └── models.py            # Pydantic models
├── frontend/
│   └── index.html           # Single-file UI (Tailwind + Alpine.js)
├── scripts/
│   ├── generate_claims.py   # Generate 100 synthetic claims
│   ├── generate_history.py  # Generate 50K history rows
│   ├── seed_db.py           # Load data into PostgreSQL
│   └── split_data.py        # Dev/test split with seed
├── database/
│   ├── schema.sql           # Table definitions, constraints, indexes
│   └── seed.sql             # Initial policy rules and employees
├── tests/
│   ├── test_rules.py        # Policy rule unit tests
│   └── test_api.py          # API smoke tests
├── docs/
│   ├── architecture.md
│   ├── data_model.md
│   ├── api_reference.md
│   ├── evaluation.md
│   ├── runbook.md
│   └── limitations.md
├── predictions/             # Sealed test set predictions
├── docker-compose.yml
├── .env.example
├── requirements.txt
├── DATA.md
└── AI_USAGE.md
```

## Setup (planned)

```bash
# One-command startup
docker compose up --build

# Run tests
pytest tests/ -v

# Generate and load data
python scripts/generate_claims.py
python scripts/generate_history.py
python scripts/seed_db.py
```

Environment variables (`.env.example`):
```
DATABASE_URL=postgresql://user:pass@localhost:5432/claims
GROQ_API_KEY=your_groq_api_key_here
LLM_MODEL=llama-3.3-70b-versatile
```

## Hackathon priorities

| Criterion | Weight |
|---|---:|
| Sealed test results and baseline | 35% |
| Approach and ML/data reasoning | 25% |
| Evaluation and error analysis | 20% |
| Code quality and reproducibility | 20% |

Build order: Level 1 (Extract) → Level 2 (Decide) → Level 3 (Ship). Accuracy and reproducibility before visual polish.

## Submission checklist

- [ ] Repository from starter template by 10:15
- [ ] Commits from every member throughout the day
- [ ] Predictions file (one decision + rule per sealed test claim)
- [ ] Data scripts (generate, split, schema, seed) — one command
- [ ] docs/ folder (architecture, data model, API, evaluation, runbook, limitations)
- [ ] Pinned dependencies, .env.example, no secrets
- [ ] Automated tests (policy rules + API smoke)
- [ ] /health and /version endpoints
- [ ] README.md with approach, results, schema rationale, query plans, member contributions
- [ ] AI_USAGE.md (tools used + 3 AI mistakes caught)
- [ ] DATA.md (generation method, size, fields, split method)
- [ ] Deployed URL (optional)

## Open decisions

LLM provider confirmed as Groq (Llama 3.3 70B free tier). Final policy rules to be adapted at kickoff when new requirements are announced. Deployment target is Render free tier if time permits. Team size: 2 active contributors.
