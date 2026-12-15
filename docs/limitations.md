# Limitations

Decisions are recommendations. Under the policy, a finance reviewer confirms them.

## Evaluation

- **End-to-end accuracy is not known yet.** The dev result assumes perfect extraction, and the sealed test set has not been run. See [evaluation.md](evaluation.md).
- **All data is synthetic** and generated from a few templates.

## Reading bills

- **Text only.** Photos, scans and PDFs are not supported.
- **The LLM can misread a bill.** Bill, GST and approval numbers are checked against the text. Vendor, date, amount, category and alcohol items are not.
- **A misread vendor weakens duplicate detection,** because duplicates match on vendor, bill number, date and amount. Letter case is ignored, but "IRCTC" and "IRCTC Ticket" count as different vendors.
- **Incomplete bills are not saved.** A bill without a readable vendor, bill number, date, amount or category returns `needs_more_info` and leaves no record.

## Checking the policy

- **GST numbers are checked by format only.** The check accepts 13 to 15 characters because the synthetic data uses 14. Real numbers have 15. No government lookup is made.
- **Approval references are not verified.** Any reference stated on the bill is accepted.
- **Unknown train class is approved,** with a note in the reason.
- **Claim history is not used.** Duplicates and caps look only at claims checked by this system, not at the 50,000 rows in `claims_history`.
- **A new kind of rule needs a code change.** Only the numeric limits can be changed in the database.
- **The policy text does not mention resubmission.** Rule 11 rejects any bill already submitted, while the system lets an employee complete a `needs_more_info` claim.

## Operation

- **No authentication.** Anyone who can reach the API can submit claims for any employee and read every claim. Do not expose it publicly as it is.
- **Bill text is sent to Groq,** including any personal or medical details in it.
- **It depends on one LLM provider.** If Groq is down or the quota is used up, no claims can be checked. Nothing is queued.
- **Only the latest decision is stored.** A resubmission overwrites the earlier one, which then remains only in the server log.
- **Bill age uses the server's date.** A server outside India could be a day off around midnight.
- **`GET /claims` has no pagination** and will slow down as claims grow.
- **There is no web interface yet,** only the API.
