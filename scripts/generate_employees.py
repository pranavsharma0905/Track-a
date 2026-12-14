"""Generate 15 synthetic employees (7 L1, 5 L2, 3 L3) and save to data/employees.json"""

import json
import os
import random

random.seed(42)

EMPLOYEES = [
    # L1 — Fresher/Intern (7)
    {"id": 1, "name": "Priya Sharma", "email": "priya.sharma@company.com", "grade": "L1", "department": "Engineering"},
    {"id": 2, "name": "Rahul Verma", "email": "rahul.verma@company.com", "grade": "L1", "department": "Sales"},
    {"id": 3, "name": "Ananya Reddy", "email": "ananya.reddy@company.com", "grade": "L1", "department": "Marketing"},
    {"id": 4, "name": "Karthik Nair", "email": "karthik.nair@company.com", "grade": "L1", "department": "Engineering"},
    {"id": 5, "name": "Sneha Patel", "email": "sneha.patel@company.com", "grade": "L1", "department": "Operations"},
    {"id": 6, "name": "Arjun Das", "email": "arjun.das@company.com", "grade": "L1", "department": "Engineering"},
    {"id": 7, "name": "Meera Iyer", "email": "meera.iyer@company.com", "grade": "L1", "department": "HR"},

    # L2 — Mid-level (5)
    {"id": 8, "name": "Vikram Singh", "email": "vikram.singh@company.com", "grade": "L2", "department": "Engineering"},
    {"id": 9, "name": "Deepa Menon", "email": "deepa.menon@company.com", "grade": "L2", "department": "Sales"},
    {"id": 10, "name": "Amit Kumar", "email": "amit.kumar@company.com", "grade": "L2", "department": "Operations"},
    {"id": 11, "name": "Kavitha Rajan", "email": "kavitha.rajan@company.com", "grade": "L2", "department": "Marketing"},
    {"id": 12, "name": "Suresh Pillai", "email": "suresh.pillai@company.com", "grade": "L2", "department": "Engineering"},

    # L3 — Senior (3)
    {"id": 13, "name": "Rajesh Krishnan", "email": "rajesh.krishnan@company.com", "grade": "L3", "department": "Engineering"},
    {"id": 14, "name": "Sunita Joshi", "email": "sunita.joshi@company.com", "grade": "L3", "department": "Sales"},
    {"id": 15, "name": "Mohan Rao", "email": "mohan.rao@company.com", "grade": "L3", "department": "Operations"},
]

os.makedirs("data", exist_ok=True)
with open("data/employees.json", "w") as f:
    json.dump(EMPLOYEES, f, indent=2)

print(f"Generated {len(EMPLOYEES)} employees:")
for grade in ["L1", "L2", "L3"]:
    count = sum(1 for e in EMPLOYEES if e["grade"] == grade)
    print(f"  {grade}: {count}")
