# API reference

Base URL for local use: `http://localhost:8000`. Interactive docs are at `/docs`. There is no authentication.

## Roles

Some endpoints take a `role` query parameter: `employee`, `finance_reviewer` or `administrator`. **The caller states its own role and nothing verifies it.** It exists so the UI can show the right data, not to protect it. Leaving `role` out of a GET request returns everything.

| Method | Path | Purpose |
|---|---|---|
| POST | [/claims/check](#post-claimscheck) | Check a bill and save the decision |
| GET | [/claims](#get-claims) | List saved claims |
| GET | [/claims/{id}](#get-claimsid) | Get one claim |
| POST | [/claims/{id}/review](#post-claimsidreview) | Approve or reject a claim as a finance reviewer or administrator |
| GET | [/audit](#get-audit) | List every decision ever saved |
| GET | [/policies](#get-policies) | List the policy rules |
| GET | [/policies/search](#get-policiessearch) | Search the policy rules |
| PUT | [/policies/{rule_number}](#put-policiesrule_number) | Change a rule's limits |
| GET | [/health](#get-health) | Health check |
| GET | [/version](#get-version) | Commit and LLM model |

## POST /claims/check

| Field | Type | Notes |
|---|---|---|
| `employee_id` | integer | Must exist in `employees` |
| `bill_text` | string | 1 to 20,000 characters |

The text must contain the vendor, bill number, date, amount and enough detail to tell the category. Include the GST number, trip purpose and travel dates when available, because several rules depend on them.

```bash
curl -X POST http://localhost:8000/claims/check \
  -H 'Content-Type: application/json' \
  -d '{
    "employee_id": 4,
    "bill_text": "Bill from Ola Cabs\nDate: 2026-11-30\nAmount: Rs.160.16\nBill No: OLA-2026-0028\nPurpose: Late night release deployment\nTravel dates: 2026-11-30 to 2026-11-30"
  }'
```

```json
{
  "claim_id": 4,
  "decision": "approve",
  "rule_number": null,
  "reason": "Within all applicable policy limits.",
  "extracted_fields": {
    "vendor": "Ola Cabs",
    "date": "2026-11-30",
    "amount": "160.16",
    "category": "cab",
    "gst_number": null,
    "bill_number": "OLA-2026-0028",
    "trip_purpose": "Late night release deployment",
    "travel_start": "2026-11-30",
    "travel_end": "2026-11-30",
    "alcohol_items": [],
    "trip_time": null,
    "is_late_night": true,
    "is_airport_trip": false,
    "hotel_nights": null,
    "train_class": null,
    "approval_reference": null
  },
  "daily_total": 160.16,
  "retrieved_rules": [
    {"rule_number": 11, "title": "Duplicate bill rejection", "matched": ["bill"]},
    {"rule_number": 3, "title": "Cab time and purpose restriction", "matched": ["cab"]}
  ]
}
```

`retrieved_rules` is shortened here.

| Response field | Meaning |
|---|---|
| `claim_id` | ID of the saved claim. `null` if nothing was saved. |
| `decision` | `approve`, `reject` or `needs_more_info` |
| `rule_number` | Rule that decided the claim. `null` for approvals, and when required details are missing or the date is in the future. |
| `reason` | One-line explanation |
| `extracted_fields` | What the LLM read. `amount` is a string, to keep it exact. |
| `daily_total` | This claim plus the employee's approved claims in the same category on the same day. `null` if nothing was saved. |
| `retrieved_rules` | Rules that full-text search chose for the engine to check, most relevant first. `matched` lists the search words found in the rule, and is empty if the safety net added it. The list is empty when the claim stopped before this step, for example as a duplicate. |

### Other outcomes

These also return status 200. `extracted_fields` and `retrieved_rules` are left out here for brevity.

Rejected under a rule:

```json
{
  "claim_id": 3,
  "decision": "reject",
  "rule_number": 3,
  "reason": "Rule 3 (Cab time and purpose restriction): Cab at 14:30 is neither after 9 PM nor an airport trip, as L2 requires.",
  "daily_total": 549.68
}
```

Duplicate:

```json
{
  "claim_id": null,
  "decision": "reject",
  "rule_number": 11,
  "reason": "Rule 11 (Duplicate bill rejection): already submitted as claim #79 (same vendor, bill number, date and amount).",
  "daily_total": null
}
```

Required details missing:

```json
{
  "claim_id": null,
  "decision": "needs_more_info",
  "rule_number": null,
  "reason": "Could not read from the bill: bill number. The claim was not saved; please resubmit with these details.",
  "daily_total": null
}
```

### Resubmitting a claim

When a saved claim is `needs_more_info`, the same employee can send the bill again with the missing details. The claim keeps its ID and is re-evaluated. Send the **complete** bill text, because it replaces the earlier text. The bill is matched on vendor, bill number, date and amount.

### Errors

Errors have the form `{"detail": "Employee 99 not found."}`. For 422, `detail` is a list of validation problems.

| Status | Cause |
|---|---|
| 403 | The stated role may not do this |
| 404 | Unknown employee or claim |
| 422 | Missing, blank or invalid input |
| 500 | `policy_rules` is missing a limit |
| 502 | LLM unavailable, API key rejected, or no usable answer after two attempts |
| 503 | LLM rate limit reached, or a database error |

## GET /claims

Returns saved claims, newest first, without pagination. With `role=employee`, `employee_id` is required and only that employee's claims are returned.

```bash
curl http://localhost:8000/claims
curl 'http://localhost:8000/claims?role=employee&employee_id=4'
```

```json
[
  {
    "id": 4,
    "employee_id": 4,
    "employee_name": "Karthik Nair",
    "employee_grade": "L1",
    "vendor": "Ola Cabs",
    "bill_number": "OLA-2026-0028",
    "date": "2026-11-30",
    "amount": 160.16,
    "category": "cab",
    "gst_number": null,
    "trip_purpose": "Late night release deployment",
    "travel_dates": "2026-11-30 to 2026-11-30",
    "raw_text": "Bill from Ola Cabs\nDate: 2026-11-30\n...",
    "created_at": "2026-12-15T06:06:35.580000",
    "decision": "approve",
    "rule_number": null,
    "reason": "Within all applicable policy limits.",
    "decided_by": "system",
    "decided_at": "2026-12-15T06:06:35.580000"
  }
]
```

## GET /claims/{id}

Returns one claim in the same format as an item from `GET /claims`. With `role=employee` and `employee_id`, another employee's claim returns 404.

```bash
curl http://localhost:8000/claims/4
```

An unknown ID returns 404: `{"detail": "Claim 9999 not found."}`

## POST /claims/{id}/review

Replaces the claim's decision with a person's. Requires `role=finance_reviewer` or `role=administrator`.

| Field | Type | Notes |
|---|---|---|
| `decision` | string | `approve` or `reject` |
| `reason` | string | Required, up to 1,000 characters |

```bash
curl -X POST 'http://localhost:8000/claims/3/review?role=finance_reviewer' \
  -H 'Content-Type: application/json' \
  -d '{"decision": "approve", "reason": "Urgent client visit, confirmed by manager"}'
```

Returns the updated claim in the `GET /claims` format, with `decided_by` set to the role used. An approval clears `rule_number`; a rejection keeps the rule already cited, if any. A claim approved this way counts toward the employee's caps.

## GET /audit

Returns every saved decision, newest first, including ones later replaced. If `role` is given, it must be `administrator`. Submissions that were never saved, such as duplicates, are not included.

```bash
curl 'http://localhost:8000/audit?role=administrator'
```

```json
[
  {
    "id": 31,
    "claim_id": 3,
    "employee_name": "Amit Kumar",
    "vendor": "Rapido",
    "bill_number": "RPD-2026-0067",
    "amount": 549.68,
    "decided_by": "finance_reviewer",
    "previous_decision": "reject",
    "decision": "approve",
    "rule_number": null,
    "reason": "Urgent client visit, confirmed by manager",
    "created_at": "2026-12-15T08:24:38.120000Z"
  }
]
```

## GET /policies

Returns the 12 rules from the database. Limits are `null` for rules without a numeric limit. The response is shortened here.

```bash
curl http://localhost:8000/policies
```

```json
[
  {
    "rule_number": 1,
    "title": "Daily meal cap",
    "category": "meal",
    "rule_text": "Meal daily cap per employee",
    "l1_limit": 500.0,
    "l2_limit": 800.0,
    "l3_limit": 1500.0
  }
]
```

## GET /policies/search

Returns the rules whose text matches any word in `q`, most relevant first. `q` is required, up to 200 characters. Word forms match each other, so "reimbursed" finds "reimbursement". Synonyms do not.

```bash
curl 'http://localhost:8000/policies/search?q=hotel+approval'
```

This returns Rules 6, 5 and 12. The first is shown here.

```json
[
  {
    "rule_number": 6,
    "category": "hotel",
    "rule_text": "Prior approval needed for over-cap hotels (L1/L2 only)",
    "l1_limit": null,
    "l2_limit": null,
    "l3_limit": null,
    "rank": 0.06079271,
    "title": "Prior approval for over-cap hotels"
  }
]
```

`rank` is only useful for comparing results of the same search. If nothing matches, the response is `[]`.

## PUT /policies/{rule_number}

Changes the limits of rule 1, 4, 5, 8, 9 or 12. Requires `role=administrator`. Other rules have no adjustable limits and return 400. Limits must be above 0, and whole days for Rule 12.

```bash
curl -X PUT 'http://localhost:8000/policies/1?role=administrator' \
  -H 'Content-Type: application/json' \
  -d '{"l1_limit": 600, "l2_limit": 800, "l3_limit": 1500}'
```

Returns the updated rule. The change applies from the next claim. It does not update `policy.md`.

## GET /health

Shows that the server is running. It does not check the database or the LLM.

```bash
curl http://localhost:8000/health
```

```json
{"status": "healthy"}
```

## GET /version

```bash
curl http://localhost:8000/version
```

```json
{"commit": "f7a5b039c54541c4bbfd1eff0afd3d80de583de2", "model": "openai/gpt-oss-120b"}
```

`commit` comes from the `GIT_SHA` environment variable if set, otherwise from git, otherwise it is `"unknown"`.
