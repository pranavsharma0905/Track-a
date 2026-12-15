# Runbook

Run all commands from the project root. They are written for macOS and Linux.

## Start with Docker

You need Docker and a [Groq API key](https://console.groq.com/keys). Ports 5432, 8000 and 8080 must be free.

```bash
cp .env.example .env        # then set GROQ_API_KEY in .env
docker compose up --build
```

This starts PostgreSQL, Adminer and the app. On the first start, the app creates the tables and loads the data. Claims are kept in a Docker volume between restarts.

To show the right commit in `GET /version`, rebuild after committing.

The web UI is at http://localhost:8000. The demo logins all use the password `pass123`:

| Username | Opens as |
|---|---|
| `employee1` to `employee7` | Employee, for employee IDs 1 to 7 |
| `reviewer1`, `reviewer2` | Finance Reviewer |
| `admin1` | Administrator |

Interactive API docs are at http://localhost:8000/docs. Adminer, a database browser, is at http://localhost:8080 (system PostgreSQL, server `db`; the username, password and database are in `docker-compose.yml`).

## Run without Docker for development

The app runs on your machine and restarts when the code changes. Only PostgreSQL and Adminer run in Docker. You also need Python 3.10 or later.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then set GROQ_API_KEY in .env

docker compose stop app     # free port 8000 if the app is running in Docker
docker compose up -d db adminer
python scripts/load_data.py # creates the tables and loads the data if needed

uvicorn backend.main:app --reload
```

If `load_data.py` cannot connect, PostgreSQL is still starting. Wait a few seconds and run it again.

## Check that it works

```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8000/claims/check \
  -H 'Content-Type: application/json' \
  -d '{"employee_id": 1, "bill_text": "Swiggy\nBill No: DEMO-1\nDate: '"$(date +%F)"'\nLunch\nTotal: Rs 250"}'
```

The second command should return `"decision": "approve"`. It saves a claim, so clear it before an evaluation.

## Run the tests

```bash
pytest tests/ -v
```

PostgreSQL must be running and the development setup above must be installed. The tests create and drop their own temporary database, and they make no Groq calls.

GitHub Actions runs `ruff check .` and the tests on every push. See [.github/workflows/ci.yml](../.github/workflows/ci.yml).

## Common tasks

**Clear all claims** before an evaluation run. This deletes every bill and decision and keeps the employees, rules and history:

```bash
docker exec claims_db psql -U claims_user -d claims_db -c "TRUNCATE bills, decisions RESTART IDENTITY"
```

The audit log is kept on purpose. To clear it as well, add `audit_log` to the list of tables.

**Rebuild the database.** This deletes all data. Start the app again to reload it.

```bash
docker compose down -v
```

**Change a grade limit.** In the web UI, choose Administrator, then Policy rules. It applies to the next claim. Make the same change in `policy.md` and `scripts/load_data.py`.

**Change the model.** Set `LLM_MODEL` in `.env`, then run `docker compose up -d` or restart the development server. `GET /version` shows the model in use.

**Read the decision log.** Every decision is printed to the server's output on a line containing `decision claim_id=`. The line containing `rules claim_id=` shows which rules were retrieved for the claim and why.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `port is already allocated` or `address already in use` | Another copy is using the port. Stop the development server, or run `docker compose stop app`. |
| `Missing environment variables` at startup | `.env` is missing or has no `GROQ_API_KEY`. |
| `connection refused` at startup | PostgreSQL is not running. Run `docker compose up -d db`. |
| `Database tables are missing` at startup | Run `python scripts/load_data.py`. |
| 502 "rejected the API key" | Check `GROQ_API_KEY` and restart the server. |
| 502 "unavailable", and the log says the model does not exist | Groq has retired the model. Set a current one in `LLM_MODEL`. |
| 503 "rate limited" | Wait a minute. If it continues, the daily Groq quota may be used up. |
| A claim is unexpectedly a Rule 11 duplicate | It was saved by an earlier run. Clear all claims. |
