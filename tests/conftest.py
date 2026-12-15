"""Shared fixtures.

API tests run against a temporary PostgreSQL database that is created from
database/schema.sql and dropped afterwards, so real claims are never touched.
The LLM is faked, so the tests need no API key and use no Groq quota.
"""

import json
import os
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit, urlunsplit

import psycopg2
import pytest
from dotenv import load_dotenv
from psycopg2 import sql

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
MAIN_DB_URL = os.getenv(
    "DATABASE_URL", "postgresql://claims_user:claims_pass@localhost:5432/claims_db"
)
TEST_DB = f"claims_test_{os.getpid()}"

# Set before backend.main is imported; its load_dotenv() does not override these.
os.environ["DATABASE_URL"] = urlunsplit(urlsplit(MAIN_DB_URL)._replace(path=f"/{TEST_DB}"))
os.environ["GROQ_API_KEY"] = "test-key"

from fastapi.testclient import TestClient  # noqa: E402

from backend import main  # noqa: E402

# (rule_number, category, L1, L2, L3), as written in policy.md
POLICY_LIMITS = [
    (1, "meal", 500, 800, 1500),
    (2, "meal", None, None, None),
    (3, "cab", None, None, None),
    (4, "cab", 800, 1500, 3000),
    (5, "hotel", 2000, 4000, 8000),
    (6, "hotel", None, None, None),
    (7, "train", None, None, None),
    (8, "health", 1000, 3000, 10000),
    (9, "all", 500, 500, 500),
    (10, "all", None, None, None),
    (11, "all", None, None, None),
    (12, "all", 2, 5, 10),
]


def run_admin(statement: str) -> None:
    conn = psycopg2.connect(MAIN_DB_URL, connect_timeout=5)
    conn.autocommit = True  # CREATE/DROP DATABASE cannot run in a transaction
    try:
        with conn.cursor() as cur:
            cur.execute(sql.SQL(statement).format(sql.Identifier(TEST_DB)))
    finally:
        conn.close()


@pytest.fixture(scope="session")
def test_database():
    try:
        run_admin("CREATE DATABASE {}")
    except psycopg2.OperationalError as exc:
        pytest.fail(f"PostgreSQL is not reachable. Run: docker compose up -d db\n{exc}", pytrace=False)
    try:
        conn = psycopg2.connect(os.environ["DATABASE_URL"])
        with conn, conn.cursor() as cur:
            cur.execute((ROOT / "database" / "schema.sql").read_text())
            for e in json.loads((ROOT / "data" / "employees.json").read_text()):
                cur.execute(
                    "INSERT INTO employees (id, name, email, grade, department) VALUES (%s, %s, %s, %s, %s)",
                    (e["id"], e["name"], e["email"], e["grade"], e["department"]),
                )
            for number, category, l1, l2, l3 in POLICY_LIMITS:
                cur.execute(
                    """INSERT INTO policy_rules (rule_number, category, rule_text, l1_limit, l2_limit, l3_limit)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (number, category, f"Rule {number}", l1, l2, l3),
                )
        conn.close()
        yield
    finally:
        run_admin("DROP DATABASE IF EXISTS {} WITH (FORCE)")


def fake_completion(*, messages, **_):
    """Stand in for Groq: the test bill text is already the JSON to extract."""
    message = SimpleNamespace(content=messages[-1]["content"])
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


@pytest.fixture
def client(test_database):
    with TestClient(main.app) as test_client:
        main.app.state.llm = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=fake_completion))
        )
        with main.db_cursor() as cur:
            cur.execute("TRUNCATE bills, decisions RESTART IDENTITY")
        yield test_client


@pytest.fixture
def submit(client):
    """Submit a claim through the API and return the decision."""
    def _submit(employee_id: int, **fields) -> dict:
        bill = {
            "vendor": "Swiggy",
            "bill_number": "SWG-1",
            "date": main.date.today().isoformat(),
            "amount": 300,
            "category": "meal",
            "gst_number": "29ABCDE1234F1Z5",
        } | fields
        response = client.post(
            "/claims/check", json={"employee_id": employee_id, "bill_text": json.dumps(bill)}
        )
        assert response.status_code == 200, response.text
        return response.json()
    return _submit
