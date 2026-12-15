-- Run by the server at every startup, so each statement must be safe to repeat.

-- Administrators can review claims as well as finance reviewers.
ALTER TABLE decisions DROP CONSTRAINT IF EXISTS decisions_decided_by_check;
ALTER TABLE decisions ADD CONSTRAINT decisions_decided_by_check
    CHECK (decided_by IN ('system', 'finance_reviewer', 'administrator'));

ALTER TABLE audit_log DROP CONSTRAINT IF EXISTS audit_log_decided_by_check;
ALTER TABLE audit_log ADD CONSTRAINT audit_log_decided_by_check
    CHECK (decided_by IN ('system', 'finance_reviewer', 'administrator'));
