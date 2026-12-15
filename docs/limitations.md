# Limitations

Decisions are recommendations. Under the policy, a finance reviewer confirms them.

## Evaluation

- **The test set is small.** End-to-end accuracy is 28/30 (93.3%) on the sealed test set. Both errors are missed duplicates whose originals were in the dev set. See [evaluation.md](evaluation.md).
- **Six rules are not in the sealed test:** 1, 4, 5, 8, 10 and 12. They are covered by the automated tests, and Rules 1 and 10 also by the dev set.
- **All data is synthetic** and generated from a few templates.

## Reading bills

- **No photos or scans.** The API accepts text only. The web UI can also read `.txt` files and PDFs that contain selectable text.
- **The LLM can misread a bill.** Bill, GST and approval numbers are checked against the text. Vendor, date, amount, category and alcohol items are not.
- **A misread vendor weakens duplicate detection,** because duplicates match on vendor, bill number, date and amount. Letter case is ignored, but "IRCTC" and "IRCTC Ticket" count as different vendors.
- **Incomplete bills are not saved.** A bill without a readable vendor, bill number, date, amount or category returns `needs_more_info` and leaves no record.

## Checking the policy

- **GST numbers are checked by format only.** The check accepts 13 to 15 characters because the synthetic data uses 14. Real numbers have 15. No government lookup is made.
- **Approval references are not verified.** Any reference stated on the bill is accepted.
- **Unknown train class is approved,** with a note in the reason.
- **Claim history is not used.** Duplicates and caps look only at claims checked by this system, not at the 50,000 rows in `claims_history`.
- **A new kind of rule needs a code change.** Only the numeric limits can be changed in the database. Full-text search would find a newly added rule, but the engine would have no check for it.
- **Policy search does not know synonyms.** "Taxi" does not find the cab rules.
- **The policy text does not mention resubmission.** Rule 11 rejects any bill already submitted, while the system lets an employee complete a `needs_more_info` claim.

## Operation

- **No authentication.** The role screen only changes what the UI shows. Anyone who can reach the API can claim any role, act for any employee and read every claim. Do not expose it publicly as it is.
- **The audit log does not name people.** It shows the reviewer's role, and does not show when an administrator submitted a claim for an employee. It also leaves out policy limit changes, which appear only in the server log.
- **Changing a limit does not update `policy.md`,** so the two can drift apart.
- **Bill text is sent to Groq,** including any personal or medical details in it.
- **It depends on one LLM provider.** If Groq is down or the quota is used up, no claims can be checked. Nothing is queued.
- **Bill age uses the server's date.** A server outside India could be a day off around midnight.
- **`GET /claims` has no pagination** and will slow down as claims grow.
