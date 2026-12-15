-- Run by the server at every startup, so each statement must be safe to repeat.

-- Full-text search over rule_text. PostgreSQL keeps a generated column up to date.
ALTER TABLE policy_rules ADD COLUMN IF NOT EXISTS search_vector tsvector
    GENERATED ALWAYS AS (to_tsvector('english', rule_text)) STORED;

CREATE INDEX IF NOT EXISTS idx_policy_rules_search ON policy_rules USING GIN (search_vector);
