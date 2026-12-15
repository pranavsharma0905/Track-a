"""Smoke tests for every endpoint."""


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_version(client):
    response = client.get("/version")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"commit", "model"}
    assert body["commit"] and body["model"]


def test_policies(client):
    response = client.get("/policies")
    assert response.status_code == 200
    rules = response.json()
    assert [rule["rule_number"] for rule in rules] == list(range(1, 13))
    assert (rules[0]["l1_limit"], rules[0]["l2_limit"], rules[0]["l3_limit"]) == (500, 800, 1500)


def test_check_claim(submit):
    result = submit(1)
    assert set(result) == {
        "claim_id", "decision", "rule_number", "reason", "extracted_fields", "daily_total",
        "retrieved_rules",
    }
    assert (result["decision"], result["rule_number"], result["daily_total"]) == ("approve", None, 300)
    assert result["extracted_fields"]["vendor"] == "Swiggy"


def test_check_claim_missing_bill_number_is_not_saved(submit, client):
    result = submit(1, bill_number=None)
    assert (result["decision"], result["claim_id"]) == ("needs_more_info", None)
    assert "bill number" in result["reason"]
    assert client.get("/claims").json() == []


def test_check_claim_unknown_employee(client):
    response = client.post("/claims/check", json={"employee_id": 999, "bill_text": "Any bill"})
    assert response.status_code == 404


def test_check_claim_blank_bill(client):
    response = client.post("/claims/check", json={"employee_id": 1, "bill_text": "  "})
    assert response.status_code == 422


def test_list_claims(submit, client):
    assert client.get("/claims").json() == []
    submit(1, bill_number="A-1", amount=200)
    submit(1, bill_number="A-2", amount=900)
    response = client.get("/claims")
    assert response.status_code == 200
    assert [(c["bill_number"], c["decision"]) for c in response.json()] == [
        ("A-2", "reject"), ("A-1", "approve"),  # newest first
    ]


def test_get_claim(submit, client):
    claim_id = submit(1)["claim_id"]
    response = client.get(f"/claims/{claim_id}")
    assert response.status_code == 200
    claim = response.json()
    assert (claim["id"], claim["vendor"], claim["amount"]) == (claim_id, "Swiggy", 300)
    assert (claim["decision"], claim["employee_grade"]) == ("approve", "L1")


def test_get_unknown_claim(client):
    assert client.get("/claims/999").status_code == 404
