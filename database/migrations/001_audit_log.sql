-- Run by the server at every startup, so each statement must be safe to repeat.

-- Who made the current decision: the rule engine or a person.
ALTER TABLE decisions ADD COLUMN IF NOT EXISTS decided_by VARCHAR(20) NOT NULL DEFAULT 'system'
    CHECK (decided_by IN ('system', 'finance_reviewer'));

-- Append-only history. decisions keeps just the latest decision for each claim.
-- Claim details are copied and there is no foreign key, so the history stays
-- readable after claims are cleared.
CREATE TABLE IF NOT EXISTS audit_log (
    id SERIAL PRIMARY KEY,
    claim_id INTEGER NOT NULL,
    employee_name VARCHAR(100) NOT NULL,
    vendor VARCHAR(100) NOT NULL,
    bill_number VARCHAR(50) NOT NULL,
    amount DECIMAL(10,2) NOT NULL,
    decided_by VARCHAR(20) NOT NULL CHECK (decided_by IN ('system', 'finance_reviewer')),
    previous_decision VARCHAR(20),
    decision VARCHAR(20) NOT NULL CHECK (decision IN ('approve', 'reject', 'needs_more_info')),
    rule_number INTEGER,
    reason TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- First run only: record decisions made before the audit log existed.
INSERT INTO audit_log (claim_id, employee_name, vendor, bill_number, amount,
                       decided_by, decision, rule_number, reason, created_at)
SELECT b.id, e.name, b.vendor, b.bill_number, b.amount,
       d.decided_by, d.decision, d.rule_number, d.reason, d.created_at
FROM decisions d
JOIN bills b ON b.id = d.bill_id
JOIN employees e ON e.id = b.employee_id
WHERE NOT EXISTS (SELECT 1 FROM audit_log)
ORDER BY d.created_at, d.id;
