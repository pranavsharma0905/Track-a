"""Generate 50,000 synthetic historical claims for the claims_history table."""

import json
import csv
import os
import random
from datetime import datetime, timedelta

random.seed(42)

with open("data/employees.json") as f:
    EMPLOYEES = json.load(f)

VENDORS = {
    "meal": ["Swiggy", "Zomato", "Dominos", "Subway", "Hotel Saravana Bhavan", "A2B Restaurant"],
    "cab": ["Uber India", "Ola Cabs", "Rapido", "Meru Cabs"],
    "hotel": ["OYO Rooms", "Taj Hotel", "Lemon Tree Hotel", "FabHotel"],
    "train": ["IRCTC", "Indian Railways"],
    "health": ["Apollo Pharmacy", "MedPlus", "Practo Clinic"],
}

CATEGORIES = ["meal", "cab", "hotel", "train", "health"]
CATEGORY_WEIGHTS = [0.40, 0.25, 0.15, 0.10, 0.10]

START_DATE = datetime(2025, 1, 1)
END_DATE = datetime(2026, 11, 30)
TOTAL_DAYS = (END_DATE - START_DATE).days

os.makedirs("data", exist_ok=True)

rows = []
for i in range(50000):
    emp = random.choice(EMPLOYEES)
    category = random.choices(CATEGORIES, weights=CATEGORY_WEIGHTS, k=1)[0]
    vendor = random.choice(VENDORS[category])

    days_offset = random.randint(0, TOTAL_DAYS)
    date = (START_DATE + timedelta(days=days_offset)).strftime("%Y-%m-%d")

    grade = emp["grade"]
    if category == "meal":
        amount = round(random.uniform(50, 1200), 2)
    elif category == "cab":
        amount = round(random.uniform(100, 2500), 2)
    elif category == "hotel":
        amount = round(random.uniform(500, 7000), 2)
    elif category == "train":
        amount = round(random.uniform(150, 3000), 2)
    else:
        amount = round(random.uniform(50, 5000), 2)

    bill_number = f"HIST-{i+1:06d}"

    rows.append({
        "id": i + 1,
        "employee_id": emp["id"],
        "date": date,
        "vendor": vendor,
        "bill_number": bill_number,
        "amount": amount,
        "category": category,
    })

# Save as CSV for easy PostgreSQL COPY loading
with open("data/claims_history.csv", "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=["id", "employee_id", "date", "vendor", "bill_number", "amount", "category"])
    writer.writeheader()
    writer.writerows(rows)

print(f"Generated {len(rows)} historical claims")
print(f"Date range: {START_DATE.strftime('%Y-%m-%d')} to {END_DATE.strftime('%Y-%m-%d')}")
print(f"\nCategory distribution:")
for cat in CATEGORIES:
    count = sum(1 for r in rows if r["category"] == cat)
    print(f"  {cat}: {count} ({count/len(rows)*100:.1f}%)")
print(f"\nEmployee distribution:")
for grade in ["L1", "L2", "L3"]:
    emp_ids = [e["id"] for e in EMPLOYEES if e["grade"] == grade]
    count = sum(1 for r in rows if r["employee_id"] in emp_ids)
    print(f"  {grade}: {count} ({count/len(rows)*100:.1f}%)")
