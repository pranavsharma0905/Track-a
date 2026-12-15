**Live demo:** https://claimguard-ai-n9n9.onrender.com/

# ClaimGuard AI — Expense Claim Checker

> ValueHealth AI hiring hackathon, Track A

ClaimGuard AI reads an expense bill, checks it against a 12-rule reimbursement policy, and returns **approve**, **reject** or **needs more info** with the rule that decided it.

| Result | |
|---|---|
| **Sealed test accuracy** | **28/30 (93.3%)**, decision and rule both correct |
| **Rules on the dev set** (LLM not used) | 69/70, against 65/70 for a baseline that checks each claim alone |
| **Automated tests** | 93, all passing |

## How it works

**The LLM reads, the code decides.** The LLM only extracts fields from the bill text. Deterministic Python rules and SQL totals make every decision, so each one can be traced to a rule and text inside a bill cannot argue its way to an approval.

```mermaid
flowchart LR
  B[Bill text, .txt or PDF] --> L[LLM extracts fields]
  L --> V[Validation]
  V --> D[Duplicate check]
  D --> S[SQL daily and monthly totals]
  S --> F[Full-text search picks<br/>the rules to check]
  F --> R[Python rule engine]
  R --> O[Decision, rule and reason]
  O --> P[(PostgreSQL and audit log)]
```

| Layer | Technology |
|---|---|
| LLM | `openai/gpt-oss-120b`, an open-weight model, on Groq |
| Backend | Python, FastAPI, Pydantic |
| Database | PostgreSQL 16 with full-text search, psycopg2, parameterized SQL, no ORM |
| Frontend | One HTML file with Tailwind CSS and Alpine.js, no build step |
| Tests | pytest and ruff, run by GitHub Actions |
| Packaging | Docker Compose |

## Setup

You need Docker and a [Groq API key](https://console.groq.com/keys).

```bash
cp .env.example .env        # then set GROQ_API_KEY in .env
docker compose up --build
```

Open http://localhost:8000. The first start creates the database and loads the data.

To run it without Docker, with `venv/bin/uvicorn backend.main:app --reload`, or if something fails, see the [runbook](docs/runbook.md).

### Demo logins

Every account uses the password `pass123`.

| Username | Role | Can do |
|---|---|---|
| `employee1` to `employee7` | Employee | Submit claims and see their own |
| `reviewer1`, `reviewer2` | Finance Reviewer | See all claims, approve or reject with a reason |
| `admin1` | Administrator | All of the above for any employee, search the policy rules, edit their limits, read the audit log |

[samples/sample_bills.md](samples/sample_bills.md) has five bills to paste, with the expected results. To try an upload, log in as `employee1` and upload [samples/sample_bill.pdf](samples/sample_bill.pdf). It should be rejected under Rule 2, because the bill includes alcohol.

### Tests

```bash
venv/bin/pytest tests/ -v
```

This needs the [development setup](docs/runbook.md#run-without-docker-for-development) and PostgreSQL running. The tests use a temporary database and a fake LLM, so they need no Groq quota. GitHub Actions runs them with a lint check on every push.

## Policy rules

The full text is in [policy.md](policy.md).

| # | Rule | L1 | L2 | L3 |
|---:|---|---|---|---|
| 1 | Daily meal cap | ₹500 | ₹800 | ₹1,500 |
| 2 | No alcohol | All grades | All grades | All grades |
| 3 | Cab time and purpose | After 9 PM or airport | After 9 PM or airport | Anytime |
| 4 | Daily cab cap | ₹800 | ₹1,500 | ₹3,000 |
| 5 | Hotel cap per night | ₹2,000 | ₹4,000 | ₹8,000 |
| 6 | Prior approval for hotels over the cap | Required | Required | Exempt |
| 7 | Highest train class | Sleeper | 2nd AC | 1st AC |
| 8 | Monthly health cap | ₹1,000 | ₹3,000 | ₹10,000 |
| 9 | GST number on bills above ₹500 | Required | Required | Required |
| 10 | Bills older than 30 days | Rejected | Rejected | Rejected |
| 11 | Duplicate bills | Rejected | Rejected | Rejected |
| 12 | Longest trip without approval | 2 days | 5 days | 10 days |

## Evaluation

The 30 sealed claims were run once through the live system, with no tuning on them.

| Expected \ Predicted | approve | reject | needs more info |
|---|---:|---:|---:|
| **approve** (21) | 21 | 0 | 0 |
| **reject** (6) | 2 | 4 | 0 |
| **needs more info** (3) | 0 | 0 | 3 |

**Both errors are missed duplicates (Rule 11).** The random split put their originals in the dev set, so the system had never seen them. The score stands as 28/30. [DATA.md](DATA.md) explains the split.

On the dev set, the whole gain over the baseline comes from the daily meal cap, which can only be checked across claims.

To run the sealed test again, start the server and run `venv/bin/python scripts/run_sealed_test.py`. **This deletes all saved claims.** Its output is [predictions/system_predictions.json](predictions/system_predictions.json). `test_predictions.json` is the answer key.

## Database

Caps depend on an employee's other claims, so SQL window functions calculate daily and monthly totals. A unique constraint blocks duplicate bills, and an append-only audit log keeps every saved decision.

`EXPLAIN ANALYZE` for one employee's daily meal total over 50,000 rows:

| | Plan | Pages read | Time |
|---|---|---:|---:|
| Without index | Sequential scan | 528 | 5.9 ms |
| With `idx_history_employee_date` | Bitmap index scan | 6 | 0.04 ms |

**Policy search.** PostgreSQL full-text search (`tsvector` with a GIN index) finds the rules relevant to each bill, and the result page shows which were found and why. Any required rule it misses is added back, and the rule engine still makes the decision. At 12 rules this saves no time. In our test PostgreSQL started using the index somewhere between 500 and 1,000 rules.

The full plans, the schema and a partitioning design for 50 million rows are in [docs/data_model.md](docs/data_model.md).

## Known limitations

- **No real security.** The logins and roles only change what the page shows. The API does not check them.
- **No photos or scans.** Only text, `.txt` files and PDFs with selectable text can be read.
- **The LLM can misread a bill.** A misread vendor name can also let a duplicate through.
- **Small, synthetic test set.** Thirty claims from a few templates do not show how it handles real bills, and no test claim covers Rules 1, 4, 5, 8, 10 or 12.
- **One LLM provider.** If Groq is down or the quota runs out, claims cannot be checked.

See [docs/limitations.md](docs/limitations.md) for the rest.

## Documentation

| Document | Contents |
|---|---|
| [Architecture](docs/architecture.md) | Request flow, rule order and policy interpretation |
| [Data model](docs/data_model.md) | Schema, design choices, query plans, full-text search and partitioning |
| [API reference](docs/api_reference.md) | Endpoints with examples |
| [Evaluation](docs/evaluation.md) | Method, results and error analysis |
| [Runbook](docs/runbook.md) | Setup, common tasks and troubleshooting |
| [Limitations](docs/limitations.md) | What the system does not do |
| [DATA.md](DATA.md) | How the data was made and split |
| [AI_USAGE.md](AI_USAGE.md) | AI tools used and mistakes caught |

## Member contributions

From the commit history:

| Member | Contributions |
|---|---|
| [Pranav Sharma](https://github.com/pranavsharma0905) | Project README and initial design |
| [vida181105](https://github.com/vida181105) | Data and policy, database, backend, tests, evaluation, frontend and documentation |
