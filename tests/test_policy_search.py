"""Full-text search over the policy rules, and its use when checking claims."""

import ast
import itertools
import json
import logging
from datetime import date
from decimal import Decimal

import pytest
from conftest import POLICY_LIMITS, ROOT

from backend import main


@pytest.fixture
def rule_texts(client):
    """Use the real rule texts from scripts/load_data.py instead of the test placeholders."""
    tree = ast.parse((ROOT / "scripts" / "load_data.py").read_text())
    rules = next(ast.literal_eval(node.value) for node in ast.walk(tree)
                 if isinstance(node, ast.Assign) and node.targets[0].id == "rules")
    with main.db_cursor() as cur:
        for number, _, text, *_ in rules:
            cur.execute("UPDATE policy_rules SET rule_text = %s WHERE rule_number = %s", (text, number))
    yield
    with main.db_cursor() as cur:
        cur.execute("UPDATE policy_rules SET rule_text = 'Rule ' || rule_number")


def search(client, q):
    response = client.get("/policies/search", params={"q": q})
    assert response.status_code == 200
    return [rule["rule_number"] for rule in response.json()]


# --- GET /policies/search ---

def test_search_ranks_best_match_first(client, rule_texts):
    results = client.get("/policies/search?q=hotel+approval").json()
    assert results[0]["rule_number"] == 6  # the only rule with both words
    assert {r["rule_number"] for r in results} == {5, 6, 12}
    ranks = [r["rank"] for r in results]
    assert ranks == sorted(ranks, reverse=True)


@pytest.mark.parametrize("word", ["reimburse", "reimbursed", "reimbursement", "REIMBURSING"])
def test_search_matches_word_forms(client, rule_texts, word):
    assert search(client, word) == [2]


@pytest.mark.parametrize("q", ["the", "zebra", "' | & ! ( :*", "\x00"])
def test_search_without_matches_is_empty(client, rule_texts, q):
    assert search(client, q) == []


@pytest.mark.parametrize("params", [{}, {"q": ""}, {"q": "x" * 201}])
def test_search_needs_a_valid_query(client, params):
    assert client.get("/policies/search", params=params).status_code == 422


# --- Retrieval when checking a claim ---

@pytest.mark.parametrize("category, expected", [
    ("meal", {1, 2, 9, 10, 11, 12}),
    ("cab", {2, 3, 4, 9, 10, 11, 12}),
    ("hotel", {2, 5, 6, 9, 10, 11, 12}),
    ("train", {2, 7, 9, 10, 11, 12}),
    ("health", {2, 8, 9, 10, 11, 12}),
])
def test_search_alone_finds_every_relevant_rule(client, rule_texts, caplog, category, expected):
    with caplog.at_level(logging.INFO, logger="claims"), main.db_cursor() as cur:
        rules = main.retrieve_rules(cur, 1, category)
    assert {rule.rule_number for rule in rules} == expected
    assert "added_by_safety_net=[]" in caplog.text
    assert f"({category}, rank" in caplog.text


def test_search_miss_cannot_approve_a_claim(submit, caplog):
    # The placeholder texts match nothing, so only the safety net supplies rules.
    with caplog.at_level(logging.INFO, logger="claims"):
        result = submit(1, category="hotel", amount=400, alcohol_items=["Wine"])
    assert (result["decision"], result["rule_number"]) == ("reject", 2)
    assert "retrieved=[] added_by_safety_net=[2, 5, 6, 9, 10, 12]" in caplog.text


def test_claim_response_lists_retrieved_rules(submit, rule_texts):
    result = submit(1, category="hotel", amount=400)
    matched = {rule["rule_number"]: rule["matched"] for rule in result["retrieved_rules"]}
    assert matched == {2: ["alcohol"], 5: ["hotel"], 6: ["hotel"], 9: ["bill"], 10: ["bill"],
                       11: ["bill"], 12: ["trip"]}
    assert all(rule["title"] for rule in result["retrieved_rules"])


def test_claim_stopped_before_retrieval_lists_no_rules(submit):
    assert submit(1, bill_number=None)["retrieved_rules"] == []
    submit(1)
    assert submit(1)["retrieved_rules"] == []  # duplicate


def test_narrowing_never_changes_a_decision():
    """Checking only the required rules gives the same verdict as checking all of them."""
    today = date(2026, 12, 15)
    options = {
        "category": ["meal", "cab", "hotel", "train", "health"],
        "amount": [400, 900, 12000],
        "date": ["2026-12-10", "2026-10-01"],
        "gst_number": [None, "29ABCDE1234F1Z5"],
        "alcohol_items": [[], ["Beer"]],
        "trip_time": [None, "14:30", "22:00"],
        "train_class": [None, "SL", "1A"],
        "travel_end": [None, "2026-12-10", "2026-12-25"],
        "approval_reference": [None, "APR-1"],
    }
    seen = set()
    for values in itertools.product(*options.values()):
        bill = main.ExtractedFields.model_validate(
            dict(zip(options, values)) | {"travel_start": "2026-12-10"})
        rules = main.GENERAL_RULES | main.CATEGORY_RULES[bill.category]
        for column, grade in enumerate(("L1", "L2", "L3"), start=2):
            limits = {row[0]: row[column] and Decimal(row[column]) for row in POLICY_LIMITS}
            args = (bill, grade, limits, bill.amount, bill.amount, today)
            verdict = main.evaluate(*args)
            assert main.evaluate(*args, rules) == verdict, json.dumps(values, default=str)
            seen.add(verdict.rule_number)
    assert seen == {None, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12}
