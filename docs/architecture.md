# Architecture

The Expense Claim Checker reads the text of an expense bill, checks it against the numbered rules in [policy.md](../policy.md), and returns `approve`, `reject` or `needs_more_info` with the rule that decided it.

**The main design choice: the LLM reads, the code decides.** The LLM turns bill text into structured fields. Python rules and SQL totals make every decision. The same fields, grade, submission date and approved claims therefore always give the same decision, every decision can be traced to a rule, and text inside a bill cannot argue its way to an approval.

## Request flow

```mermaid
flowchart TD
  C[Client] -->|employee_id, bill_text| A[POST /claims/check]
  A --> E{Employee exists?}
  E -->|no| N[404]
  E -->|yes| L[LLM extracts fields via Groq]
  L --> V[Pydantic cleans values,<br/>identifiers checked against bill text]
  V --> M{Required fields present<br/>and date not in future?}
  M -->|no| Q[needs_more_info, not saved]
  M -->|yes| D{Bill already in database?}
  D -->|approved, rejected or<br/>another employee's| R11[reject, Rule 11]
  D -->|same employee,<br/>needs_more_info| U[Update the existing bill]
  D -->|no| I[Insert the bill]
  U --> T[SQL window totals]
  I --> T
  T --> F[Full-text search finds<br/>the rules for this bill]
  F --> R[Rule engine]
  R --> S[(Save decision in PostgreSQL)]
  S --> O[Decision, rule, reason]
```

## Components

Everything runs in one FastAPI application, [backend/main.py](../backend/main.py).

| Part | Code | Responsibility |
|---|---|---|
| Extraction | `extract_fields`, `ExtractedFields` | Calls the LLM, cleans its output, drops invented identifiers |
| Rule retrieval | `retrieve_rules` | Finds the rules relevant to a bill with full-text search, adds any required rule it missed, logs both |
| Rule engine | `evaluate` | Pure function: fields, grade, limits, totals and rules to check in, verdict out |
| Claim processing | `decide_and_store` | Duplicates, resubmissions, totals and saving, in one transaction |
| Database | PostgreSQL 16 through psycopg2 | Parameterized SQL only, no ORM, pooled connections |
| LLM | `openai/gpt-oss-120b` on Groq | Called through the `openai` client in JSON mode at temperature 0 |

Grade limits come from the `policy_rules` table on every claim, so a limit can be changed without changing code. Rule titles shown in reasons come from `policy.md`, read at startup. The 30-day bill age and the allowed train classes are constants in the code.

Retrieval only narrows what the engine checks. A search miss cannot skip a required rule. See [data_model.md](data_model.md#full-text-search-on-policy_rules).

## Rule order

The first rule that fails decides the claim.

1. **Duplicate** (Rule 11), checked before the bill is saved
2. **Outright violations:** bill age (10), alcohol (2), daytime cab (3), train class (7)
3. **Missing GST** (9)
4. **Caps:** meals (1), cabs (4), health (8), then hotels (5 for L3, 6 for L1 and L2)
5. **Missing information:** cab time unknown (3), trip too long (12)

The policy does not define an order. Missing GST comes before the caps because the labelled dev claims cite Rule 9 when a bill both lacks GST and exceeds a cap.

## How the policy is interpreted

| Question | Behaviour |
|---|---|
| What counts toward a cap? | Approved claims plus the one being checked |
| L3 hotel above the cap | Rejected under Rule 5 unless the bill shows an approval reference |
| L1 or L2 hotel above the cap | `needs_more_info` under Rule 6 unless the bill shows an approval reference |
| L1 or L2 cab with no time, late-night wording or airport trip | `needs_more_info` under Rule 3 |
| Cab "after 9 PM" | After 21:00 and before 05:00 |
| Train class not stated | Approved, and the reason says so (matches the dev labels) |
| Trip length | Counts both the first and last day |
| Bill age on resubmission | Counted from the first submission |

## Handling untrusted input

- **Invented identifiers:** a bill number, GST number or approval reference that does not appear in the bill text is discarded.
- **Instructions inside a bill:** the prompt tells the model to ignore them, and the model has no field for a decision. A bill could still try to distort the extracted facts.
- **Unreadable values:** they become "not stated", which leads to `needs_more_info` when the field is required.

## Simultaneous claims

Each claim locks its employee's row for the length of the transaction. Two claims sent together cannot both miss each other's amount in a cap total. The unique constraint on `bills` catches exact duplicates sent by different employees at the same moment.

The LLM call happens before the transaction opens, so a slow response holds no database locks.
