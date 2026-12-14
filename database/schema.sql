-- Employees table
CREATE TABLE employees (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    grade VARCHAR(2) NOT NULL CHECK (grade IN ('L1', 'L2', 'L3')),
    department VARCHAR(50) NOT NULL
);

-- Bills table
CREATE TABLE bills (
    id SERIAL PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    vendor VARCHAR(100) NOT NULL,
    bill_number VARCHAR(50) NOT NULL,
    date DATE NOT NULL,
    amount DECIMAL(10,2) NOT NULL CHECK (amount > 0),
    category VARCHAR(20) NOT NULL CHECK (category IN ('meal', 'cab', 'hotel', 'train', 'health')),
    gst_number VARCHAR(30),
    trip_purpose TEXT,
    travel_dates VARCHAR(50),
    raw_text TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT unique_bill UNIQUE (vendor, bill_number, date, amount)
);

-- Decisions table
CREATE TABLE decisions (
    id SERIAL PRIMARY KEY,
    bill_id INTEGER NOT NULL UNIQUE REFERENCES bills(id),
    decision VARCHAR(20) NOT NULL CHECK (decision IN ('approve', 'reject', 'needs_more_info')),
    rule_number INTEGER,
    reason TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Policy rules table
CREATE TABLE policy_rules (
    id SERIAL PRIMARY KEY,
    rule_number INTEGER UNIQUE NOT NULL,
    category VARCHAR(20) NOT NULL,
    rule_text TEXT NOT NULL,
    l1_limit DECIMAL(10,2),
    l2_limit DECIMAL(10,2),
    l3_limit DECIMAL(10,2)
);

-- Claims history table (50K rows)
CREATE TABLE claims_history (
    id SERIAL PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    date DATE NOT NULL,
    vendor VARCHAR(100) NOT NULL,
    bill_number VARCHAR(50) NOT NULL,
    amount DECIMAL(10,2) NOT NULL CHECK (amount > 0),
    category VARCHAR(20) NOT NULL CHECK (category IN ('meal', 'cab', 'hotel', 'train', 'health'))
);

-- Indexes
CREATE INDEX idx_bills_employee_date ON bills(employee_id, date);
CREATE INDEX idx_history_employee_date ON claims_history(employee_id, date);
