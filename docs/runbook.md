# Runbook

Run all commands from the project root. They are written for macOS and Linux.

## Set up from a fresh clone

You need Docker, Python 3.10 or later, and a [Groq API key](https://console.groq.com/keys). Ports 5432, 8000 and 8080 must be free.

**1. Install the dependencies**

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

**2. Add your API key**

```bash
cp .env.example .env
```

Open `.env` and set `GROQ_API_KEY`. The other values work as they are.

**3. Start PostgreSQL**

```bash
docker compose up -d
docker exec claims_db pg_isready -U claims_user -d claims_db
```

Repeat the second command until it says "accepting connections".

**4. Create the tables and load the data (once)**

```bash
docker exec -i claims_db psql -U claims_user -d claims_db < database/schema.sql
python scripts/load_data.py
```

Expected output:

```
Employees: 15
Policy rules: 12
History rows: 50000
Done!
```

**5. Start the server**

```bash
uvicorn backend.main:app --reload
```

**6. Check that it works** (in a second terminal)

```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8000/claims/check \
  -H 'Content-Type: application/json' \
  -d '{"employee_id": 1, "bill_text": "Swiggy\nBill No: DEMO-1\nDate: '"$(date +%F)"'\nLunch\nTotal: Rs 250"}'
```

The second command should return `"decision": "approve"`. It saves a claim, so clear it before an evaluation.

The web UI is at http://localhost:8000. The demo logins all use the password `pass123`:

| Username | Opens as |
|---|---|
| `employee1` to `employee7` | Employee, for employee IDs 1 to 7 |
| `reviewer1`, `reviewer2` | Finance Reviewer |
| `admin1` | Administrator |

Interactive API docs are at http://localhost:8000/docs. Adminer, a database browser, is at http://localhost:8080 (system PostgreSQL, server `db`; the username, password and database are in `docker-compose.yml`).

## Run the tests

```bash
pytest tests/ -v
```

PostgreSQL must be running. The tests create and drop their own temporary database, and they make no Groq calls.

## Common tasks

**Clear all claims** before an evaluation run. This deletes every bill and decision and keeps the employees, rules and history:

```bash
docker exec claims_db psql -U claims_user -d claims_db -c "TRUNCATE bills, decisions RESTART IDENTITY"
```

The audit log is kept on purpose. To clear it as well, add `audit_log` to the list of tables.

**Rebuild the database.** This deletes all data. Repeat steps 3 and 4 afterwards.

```bash
docker compose down -v
```

**Change a grade limit.** In the web UI, choose Administrator, then Policy rules. It applies to the next claim. Make the same change in `policy.md` and `scripts/load_data.py`.

**Change the model.** Set `LLM_MODEL` in `.env` and restart the server. `GET /version` shows the model in use.

**Read the decision log.** Every decision is printed to the server's output on a line containing `decision claim_id=`.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `Missing environment variables` at startup | `.env` is missing or incomplete. Repeat step 2. |
| `connection refused` at startup | PostgreSQL is not running. Run `docker compose up -d`. |
| `Database tables are missing` at startup | The tables were not created. Run step 4. |
| `Key (id)=(1) already exists` from `load_data.py` | The data is already loaded. Nothing needs to be done. |
| 502 "rejected the API key" | Check `GROQ_API_KEY` and restart the server. |
| 502 "unavailable", and the log says the model does not exist | Groq has retired the model. Set a current one in `LLM_MODEL`. |
| 503 "rate limited" | Wait a minute. If it continues, the daily Groq quota may be used up. |
| A claim is unexpectedly a Rule 11 duplicate | It was saved by an earlier run. Clear all claims. |
