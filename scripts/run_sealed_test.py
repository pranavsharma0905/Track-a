"""Run the sealed test claims through the live API and score the results.

WARNING: deletes every row in bills and decisions, because earlier claims would
count as duplicates and toward the caps.

Needs the server and PostgreSQL running. From the project root:
    python scripts/run_sealed_test.py
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
API = "http://localhost:8000"
DELAY_SECONDS = 6  # Groq allows 10 requests a minute
RETRY_SECONDS = 60
MAX_ATTEMPTS = 3
DECISIONS = ["approve", "reject", "needs_more_info"]

CLAIMS_FILE = ROOT / "data" / "test_claims.json"
EXPECTED_FILE = ROOT / "predictions" / "test_predictions.json"  # the labels, despite its name
OUTPUT_FILE = ROOT / "predictions" / "system_predictions.json"


def call_api(path: str, body: dict | None = None) -> dict:
    request = urllib.request.Request(
        API + path,
        data=json.dumps(body).encode() if body else None,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=150) as response:
        return json.load(response)


def build_bill_text(claim: dict) -> str:
    """Bill text plus the details raw_text leaves out. Never add labels or notes here."""
    return "\n".join([
        claim["raw_text"],
        f"Bill No: {claim['bill_number']}",
        f"GST No: {claim['gst_number'] or 'not available'}",
        f"Purpose: {claim['trip_purpose']}",
        f"Travel dates: {claim['travel_dates']}",
    ])


def submission_order(claim: dict) -> tuple:
    """Oldest first, then by bill sequence number: the later same-day meal is the one over the cap."""
    digits = re.findall(r"\d+", claim["bill_number"])
    return claim["date"], int(digits[-1]) if digits else 0


def clear_claims() -> None:
    conn = psycopg2.connect(os.environ["DATABASE_URL"], connect_timeout=5)
    with conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM bills")
        count = cur.fetchone()[0]
        cur.execute("TRUNCATE bills, decisions RESTART IDENTITY")
    conn.close()
    print(f"Cleared {count} saved claims")


def predict(claim: dict) -> dict:
    body = {"employee_id": claim["employee_id"], "bill_text": build_bill_text(claim)}
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            result = call_api("/claims/check", body)
            return {"id": claim["id"], "decision": result["decision"],
                    "rule": result["rule_number"], "reason": result["reason"]}
        except urllib.error.HTTPError as exc:
            error = f"HTTP {exc.code}: {exc.read().decode()}"
            # 502 and 503 mean nothing was saved, so trying again is safe.
            if exc.code not in (502, 503) or attempt == MAX_ATTEMPTS:
                break
            print(f"  claim {claim['id']}: {error}; retrying in {RETRY_SECONDS}s", flush=True)
            time.sleep(RETRY_SECONDS)
        except OSError as exc:  # no retry: the claim may have been saved
            error = str(exc)
            break
    return {"id": claim["id"], "decision": "error", "rule": None, "reason": error}


def print_report(predictions: list[dict], expected: dict[int, dict]) -> None:
    pairs = [(expected[p["id"]], p) for p in predictions]
    total = len(pairs)
    decision_ok = sum(e["decision"] == p["decision"] for e, p in pairs)
    both_ok = sum((e["decision"], e["rule"]) == (p["decision"], p["rule"]) for e, p in pairs)
    errors = sum(p["decision"] == "error" for _, p in pairs)

    print(f"\nDecision accuracy:        {decision_ok}/{total} ({decision_ok / total:.1%})")
    print(f"Decision + rule accuracy: {both_ok}/{total} ({both_ok / total:.1%})")
    if errors:
        print(f"API errors (counted as wrong): {errors}")

    columns = DECISIONS + (["error"] if errors else [])
    confusion = Counter((e["decision"], p["decision"]) for e, p in pairs)
    print("\nConfusion matrix (rows expected, columns predicted)")
    print(" " * 17 + "".join(f"{c:>17}" for c in columns))
    for row in DECISIONS:
        print(f"{row:<17}" + "".join(f"{confusion[row, c]:>17}" for c in columns))

    print("\nPer rule (correct = decision and rule both match)")
    print(f"{'Rule':<10}{'Expected':>10}{'Predicted':>11}{'Correct':>9}")
    rules = {e["rule"] for e, _ in pairs} | {p["rule"] for _, p in pairs}
    for rule in sorted(rules, key=lambda r: r or 0):
        print(f"{rule or 'none':<10}"
              f"{sum(e['rule'] == rule for e, _ in pairs):>10}"
              f"{sum(p['rule'] == rule and p['decision'] != 'error' for _, p in pairs):>11}"
              f"{sum(e['rule'] == rule and (e['decision'], e['rule']) == (p['decision'], p['rule']) for e, p in pairs):>9}")

    print("\nMismatches")
    wrong = [(e, p) for e, p in pairs if (e["decision"], e["rule"]) != (p["decision"], p["rule"])]
    for e, p in wrong:
        print(f"  claim {p['id']}: expected {e['decision']} (rule {e['rule']}), "
              f"got {p['decision']} (rule {p['rule']}): {p['reason']}")
    if not wrong:
        print("  none")


def main() -> None:
    load_dotenv(ROOT / ".env")
    claims = sorted(json.loads(CLAIMS_FILE.read_text(encoding="utf-8")), key=submission_order)
    expected = {row["id"]: row for row in json.loads(EXPECTED_FILE.read_text(encoding="utf-8"))}
    if unmatched := {c["id"] for c in claims} ^ set(expected):
        sys.exit(f"Claim IDs differ between {CLAIMS_FILE.name} and {EXPECTED_FILE.name}: {sorted(unmatched)}")

    try:  # before anything is deleted
        version = call_api("/version")
    except OSError as exc:
        sys.exit(f"Cannot reach the server at {API}: {exc}\nStart it with: uvicorn backend.main:app")
    print(f"Model {version['model']}, commit {version['commit'][:7]}, {len(claims)} claims")
    clear_claims()

    predictions = []
    for number, claim in enumerate(claims, 1):
        if number > 1:
            time.sleep(DELAY_SECONDS)
        prediction = predict(claim)
        predictions.append(prediction)
        print(f"[{number}/{len(claims)}] claim {claim['id']}: {prediction['decision']} "
              f"(rule {prediction['rule']})", flush=True)

    predictions.sort(key=lambda p: p["id"])
    OUTPUT_FILE.write_text(json.dumps(predictions, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nSaved {OUTPUT_FILE.relative_to(ROOT)}")
    print_report(predictions, expected)


if __name__ == "__main__":
    main()
