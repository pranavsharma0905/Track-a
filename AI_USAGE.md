# AI usage

## Tools

| Tool | Used for |
|---|---|
| Claude Code (Claude Opus 5.5) | Generating code, tests and documentation during development |
| Groq API (`openai/gpt-oss-120b`) | Extracting fields from bill text while the app runs |

The runtime model only reads bills. Python rules and SQL make every decision. See [docs/architecture.md](docs/architecture.md).

## Three AI mistakes we caught

### 1. Building on a retired model

- **Mistake:** Claude Code wrote the backend around `llama-3.3-70b-versatile`, the model named in our plan, without checking that it was still available. Groq had shut it down on 16 August 2026.
- **Caught by:** the first live API test. Groq returned 404 for the model, so every claim check failed with a 502.
- **Fix:** switched to `openai/gpt-oss-120b`, Groq's recommended replacement, and repeated the live tests.

### 2. Counting rejected claims toward the caps

- **Mistake:** the first version of the totals query counted every submitted claim. A rejected ₹1,000 dinner used up the daily meal cap and blocked a valid ₹200 lunch.
- **Caught by:** reviewing what the SQL totals included.
- **Fix:** only approved claims and the claim being checked now count. `test_rejected_meal_does_not_use_up_daily_cap` covers it.

### 3. Expected answers saved as predictions

- **Mistake:** `scripts/generate_claims.py` copied the expected answers into `predictions/test_predictions.json`. Submitted as predictions, that file would have shown a false 100% accuracy.
- **Caught by:** checking where the file came from before submission.
- **Fix:** wrote `scripts/run_sealed_test.py`, which sends the sealed claims through the running system and saves its real answers to `predictions/system_predictions.json`. The real result is 28/30 (93.3%).

`test_predictions.json` is still in the repository as the answer key used for scoring. It does not contain predictions.
