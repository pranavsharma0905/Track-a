"""Role filtering, finance review, policy limits and the audit log."""

import pytest

from backend import main

REVIEWER = {"role": "finance_reviewer"}
ADMIN = {"role": "administrator"}


@pytest.fixture(autouse=True)
def clean_audit_log(client):
    with main.db_cursor() as cur:
        cur.execute("TRUNCATE audit_log RESTART IDENTITY")


@pytest.fixture
def restore_limits(client):
    rules = client.get("/policies").json()
    yield
    with main.db_cursor() as cur:
        for r in rules:
            cur.execute(
                "UPDATE policy_rules SET l1_limit = %s, l2_limit = %s, l3_limit = %s WHERE rule_number = %s",
                (r["l1_limit"], r["l2_limit"], r["l3_limit"], r["rule_number"]),
            )


def review(client, claim_id, decision, reason="Checked with manager", params=REVIEWER):
    return client.post(
        f"/claims/{claim_id}/review", params=params, json={"decision": decision, "reason": reason}
    )


# --- Claim visibility ---

def test_employee_sees_only_own_claims(submit, client):
    own = submit(1, bill_number="A-1")["claim_id"]
    other = submit(2, bill_number="A-2")["claim_id"]
    as_employee = {"role": "employee", "employee_id": 1}
    assert [c["id"] for c in client.get("/claims", params=as_employee).json()] == [own]
    assert client.get(f"/claims/{own}", params=as_employee).status_code == 200
    assert client.get(f"/claims/{other}", params=as_employee).status_code == 404


@pytest.mark.parametrize("params", [{}, REVIEWER, ADMIN])
def test_other_roles_see_all_claims(submit, client, params):
    submit(1, bill_number="A-1")
    submit(2, bill_number="A-2")
    assert len(client.get("/claims", params=params).json()) == 2


def test_employee_role_needs_an_employee_id(client):
    assert client.get("/claims", params={"role": "employee"}).status_code == 422


def test_unknown_role_is_rejected(client):
    assert client.get("/claims", params={"role": "boss"}).status_code == 422


# --- Finance review ---

def test_reviewer_overrides_a_rejection(submit, client):
    claim_id = submit(1, amount=900)["claim_id"]
    response = review(client, claim_id, "approve", "Client dinner, approved by CFO")
    assert response.status_code == 200
    claim = client.get(f"/claims/{claim_id}").json()
    assert claim == response.json()
    assert (claim["decision"], claim["rule_number"]) == ("approve", None)
    assert (claim["reason"], claim["decided_by"]) == ("Client dinner, approved by CFO", "finance_reviewer")


def test_administrator_can_review(submit, client):
    claim_id = submit(1, amount=900)["claim_id"]
    response = review(client, claim_id, "approve", "Approved by admin", ADMIN)
    assert response.status_code == 200
    assert (response.json()["decision"], response.json()["decided_by"]) == ("approve", "administrator")
    assert client.get("/audit", params=ADMIN).json()[0]["decided_by"] == "administrator"


def test_confirmed_rejection_keeps_its_rule(submit, client):
    claim_id = submit(1, amount=900)["claim_id"]
    claim = review(client, claim_id, "reject").json()
    assert (claim["decision"], claim["rule_number"]) == ("reject", 1)


def test_claim_approved_by_reviewer_counts_toward_cap(submit, client):
    claim_id = submit(1, bill_number="A-1", amount=900)["claim_id"]
    review(client, claim_id, "approve")
    second = submit(1, bill_number="A-2", amount=100)
    assert (second["decision"], second["rule_number"], second["daily_total"]) == ("reject", 1, 1000)


def test_reviewed_claim_cannot_be_resubmitted(submit, client):
    claim_id = submit(13, amount=900, gst_number=None)["claim_id"]
    review(client, claim_id, "reject")
    assert submit(13, amount=900)["rule_number"] == 11


@pytest.mark.parametrize("params, decision, reason, status", [
    ({"role": "employee"}, "approve", "ok", 403),
    ({}, "approve", "ok", 422),
    (REVIEWER, "approve", "   ", 422),
    (REVIEWER, "needs_more_info", "ok", 422),
])
def test_invalid_review_changes_nothing(submit, client, params, decision, reason, status):
    claim_id = submit(1, amount=900)["claim_id"]
    assert review(client, claim_id, decision, reason, params).status_code == status
    assert client.get(f"/claims/{claim_id}").json()["decided_by"] == "system"
    assert len(client.get("/audit").json()) == 1


def test_review_unknown_claim(client):
    assert review(client, 999, "approve").status_code == 404


# --- Policy limits ---

def test_admin_changes_a_limit(submit, client, restore_limits):
    assert submit(1, bill_number="A-1", amount=600)["decision"] == "reject"
    response = client.put(
        "/policies/1", params=ADMIN, json={"l1_limit": 700, "l2_limit": 800, "l3_limit": 1500}
    )
    assert (response.status_code, response.json()["l1_limit"]) == (200, 700)
    assert submit(1, bill_number="A-2", amount=600)["decision"] == "approve"


@pytest.mark.parametrize("rule, params, l1_limit, status", [
    (1, REVIEWER, 700, 403),
    (2, ADMIN, 700, 400),
    (1, ADMIN, 0, 422),
    (12, ADMIN, 2.5, 422),
])
def test_invalid_limit_change(client, rule, params, l1_limit, status):
    before = client.get("/policies").json()
    body = {"l1_limit": l1_limit, "l2_limit": 800, "l3_limit": 1500}
    assert client.put(f"/policies/{rule}", params=params, json=body).status_code == status
    assert client.get("/policies").json() == before


# --- Audit log ---

def test_audit_keeps_every_decision(submit, client):
    claim_id = submit(13, amount=900, gst_number=None)["claim_id"]
    submit(13, amount=900)
    review(client, claim_id, "reject", "Personal expense")
    entries = client.get("/audit", params=ADMIN).json()
    assert [(e["claim_id"], e["decided_by"], e["previous_decision"], e["decision"]) for e in entries] == [
        (claim_id, "finance_reviewer", "approve", "reject"),  # newest first
        (claim_id, "system", "needs_more_info", "approve"),
        (claim_id, "system", None, "needs_more_info"),
    ]
    assert entries[0]["reason"] == "Personal expense"


@pytest.mark.parametrize("role", ["employee", "finance_reviewer"])
def test_audit_is_for_administrators(client, role):
    assert client.get("/audit", params={"role": role}).status_code == 403


def test_restart_records_earlier_decisions_once(submit, client):
    submit(1)
    with main.db_cursor() as cur:
        cur.execute("TRUNCATE audit_log")
    main.migrate_database()
    main.migrate_database()
    assert [e["decision"] for e in client.get("/audit").json()] == ["approve"]
