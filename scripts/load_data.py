"""Create the tables and load employees, policy rules and claim history.

Safe to run again: it does nothing once the data is loaded. From the project root:
    python scripts/load_data.py
"""

import json
import os
import sys

import psycopg2

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://claims_user:claims_pass@localhost:5432/claims_db")

conn = psycopg2.connect(DATABASE_URL)
cur = conn.cursor()

cur.execute("SELECT to_regclass('public.employees') IS NOT NULL")
if not cur.fetchone()[0]:
    with open("database/schema.sql") as f:
        cur.execute(f.read())
    print("Created the tables")

cur.execute("SELECT EXISTS (SELECT 1 FROM employees)")
if cur.fetchone()[0]:
    print("Data is already loaded")
    sys.exit()

# 1. Load employees
with open("data/employees.json") as f:
    for e in json.load(f):
        cur.execute("INSERT INTO employees (id, name, email, grade, department) VALUES (%s, %s, %s, %s, %s)",
                    (e["id"], e["name"], e["email"], e["grade"], e["department"]))

# 2. Load policy rules
rules = [
    (1, "meal", "Meal daily cap per employee", 500, 800, 1500),
    (2, "meal", "No alcohol reimbursement", None, None, None),
    (3, "cab", "Cab time restriction: L1/L2 after 9PM or airport only, L3 anytime", 800, 1500, 3000),
    (4, "cab", "Daily cab cap per employee", 800, 1500, 3000),
    (5, "hotel", "Hotel per night cap", 2000, 4000, 8000),
    (6, "hotel", "Prior approval needed for over-cap hotels (L1/L2 only)", None, None, None),
    (7, "train", "Train class restriction: L1 Sleeper, L2 2nd AC, L3 1st AC", None, None, None),
    (8, "health", "Monthly health expense cap", 1000, 3000, 10000),
    (9, "all", "GST required on bills above 500", 500, 500, 500),
    (10, "all", "Bills older than 30 days rejected", None, None, None),
    (11, "all", "Duplicate bills rejected (same vendor, bill_number, date, amount)", None, None, None),
    (12, "all", "Max trip duration without approval: L1 2d, L2 5d, L3 10d", 2, 5, 10),
]
for r in rules:
    cur.execute("INSERT INTO policy_rules (rule_number, category, rule_text, l1_limit, l2_limit, l3_limit) VALUES (%s, %s, %s, %s, %s, %s)", r)

# 3. Load claims history (50K rows from CSV)
with open("data/claims_history.csv") as f:
    next(f)  # skip header
    cur.copy_expert("COPY claims_history (id, employee_id, date, vendor, bill_number, amount, category) FROM STDIN WITH CSV", f)

conn.commit()

# Verify
cur.execute("SELECT COUNT(*) FROM employees")
print(f"Employees: {cur.fetchone()[0]}")
cur.execute("SELECT COUNT(*) FROM policy_rules")
print(f"Policy rules: {cur.fetchone()[0]}")
cur.execute("SELECT COUNT(*) FROM claims_history")
print(f"History rows: {cur.fetchone()[0]}")

cur.close()
conn.close()
print("Done!")
