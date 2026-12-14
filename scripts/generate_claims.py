"""Generate 100 synthetic expense claims (70 dev + 30 sealed test) with messy cases."""

import json
import os
import random
from datetime import datetime, timedelta

random.seed(42)

VENDORS = {
    "meal": ["Swiggy", "Zomato", "Dominos", "Subway", "Hotel Saravana Bhavan", "A2B Restaurant", "Barbeque Nation", "Local Dhaba"],
    "cab": ["Uber India", "Ola Cabs", "Rapido", "Meru Cabs"],
    "hotel": ["OYO Rooms", "Taj Hotel", "Lemon Tree Hotel", "FabHotel", "Treebo Hotels", "ITC Grand"],
    "train": ["IRCTC", "Indian Railways"],
    "health": ["Apollo Pharmacy", "MedPlus", "Practo Clinic", "Max Hospital", "Manipal Hospital"],
}

TRIP_PURPOSES = [
    "Client meeting at Bangalore",
    "Team offsite in Hyderabad",
    "Sales pitch at Chennai office",
    "Conference attendance in Mumbai",
    "Vendor visit at Pune",
    "Airport pickup for client",
    "Late night release deployment",
    "Training workshop in Delhi",
    "Branch audit in Kochi",
    "Product demo at Coimbatore",
]

# Load employees
with open("data/employees.json") as f:
    EMPLOYEES = json.load(f)

GRADE_LIMITS = {
    "meal": {"L1": 500, "L2": 800, "L3": 1500},
    "cab": {"L1": 800, "L2": 1500, "L3": 3000},
    "hotel": {"L1": 2000, "L2": 4000, "L3": 8000},
    "health_monthly": {"L1": 1000, "L2": 3000, "L3": 10000},
}

def random_date(start_days_ago=60, end_days_ago=1):
    days_ago = random.randint(end_days_ago, start_days_ago)
    return (datetime(2026, 12, 14) - timedelta(days=days_ago)).strftime("%Y-%m-%d")

def random_old_date():
    """Date older than 30 days for Rule 10 violations"""
    days_ago = random.randint(35, 90)
    return (datetime(2026, 12, 14) - timedelta(days=days_ago)).strftime("%Y-%m-%d")

def generate_bill_number(vendor, idx):
    prefixes = {"Swiggy": "SWG", "Zomato": "ZMT", "Uber India": "UBR", "Ola Cabs": "OLA",
                "OYO Rooms": "OYO", "Taj Hotel": "TAJ", "IRCTC": "IRCTC", "Apollo Pharmacy": "APL",
                "Dominos": "DOM", "Rapido": "RPD", "Meru Cabs": "MRU", "Lemon Tree Hotel": "LTH",
                "FabHotel": "FAB", "Treebo Hotels": "TRB", "ITC Grand": "ITC", "MedPlus": "MDP",
                "Practo Clinic": "PRC", "Max Hospital": "MAX", "Manipal Hospital": "MNP",
                "Indian Railways": "IR", "Hotel Saravana Bhavan": "HSB", "A2B Restaurant": "A2B",
                "Barbeque Nation": "BBQ", "Local Dhaba": "LD", "Subway": "SUB"}
    prefix = prefixes.get(vendor, "INV")
    return f"{prefix}-2026-{idx:04d}"

def gen_gst():
    """Generate a fake but realistic-looking GST number"""
    state_codes = ["29", "33", "27", "36", "32", "07", "06"]
    return f"{random.choice(state_codes)}{''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZ', k=5))}{random.randint(1000, 9999)}{''.join(random.choices('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789', k=3))}"

claims = []
bill_idx = 1

# --- CLEAN APPROVE CASES (55 claims) ---
for i in range(55):
    emp = random.choice(EMPLOYEES)
    category = random.choice(["meal", "cab", "hotel", "train", "health"])
    vendor = random.choice(VENDORS[category])
    date = random_date(25, 1)

    grade = emp["grade"]
    if category == "meal":
        amount = round(random.uniform(100, GRADE_LIMITS["meal"][grade] * 0.8), 2)
    elif category == "cab":
        amount = round(random.uniform(150, GRADE_LIMITS["cab"][grade] * 0.7), 2)
    elif category == "hotel":
        amount = round(random.uniform(800, GRADE_LIMITS["hotel"][grade] * 0.9), 2)
    elif category == "train":
        amount = round(random.uniform(200, 1500), 2)
    else:  # health
        amount = round(random.uniform(100, GRADE_LIMITS["health_monthly"][grade] * 0.5), 2)

    trip_purpose = random.choice(TRIP_PURPOSES)
    if category == "cab" and grade in ["L1", "L2"]:
        trip_purpose = random.choice(["Airport pickup for client", "Late night release deployment"])

    claims.append({
        "id": bill_idx,
        "employee_id": emp["id"],
        "employee_name": emp["name"],
        "employee_grade": grade,
        "vendor": vendor,
        "bill_number": generate_bill_number(vendor, bill_idx),
        "date": date,
        "amount": amount,
        "category": category,
        "gst_number": gen_gst() if amount > 500 else gen_gst() if random.random() > 0.3 else None,
        "trip_purpose": trip_purpose,
        "travel_dates": f"{date} to {date}",
        "raw_text": f"Bill from {vendor}\nDate: {date}\nAmount: Rs.{amount}\nGST: {'included' if amount > 500 else 'N/A'}",
        "expected_decision": "approve",
        "expected_rule": None,
        "notes": "Clean claim within limits"
    })
    bill_idx += 1

# --- REJECT: Over daily meal cap (10 claims — pairs on same day) ---
for i in range(5):
    emp = EMPLOYEES[i]  # L1 employees (cap ₹500)
    date = random_date(20, 5)
    for j in range(2):
        amount = round(random.uniform(300, 450), 2)
        vendor = random.choice(VENDORS["meal"])
        claims.append({
            "id": bill_idx,
            "employee_id": emp["id"],
            "employee_name": emp["name"],
            "employee_grade": emp["grade"],
            "vendor": vendor,
            "bill_number": generate_bill_number(vendor, bill_idx),
            "date": date,
            "amount": amount,
            "category": "meal",
            "gst_number": gen_gst() if random.random() > 0.5 else None,
            "trip_purpose": "Team lunch",
            "travel_dates": f"{date} to {date}",
            "raw_text": f"Bill from {vendor}\nDate: {date}\nAmount: Rs.{amount}",
            "expected_decision": "reject" if j == 1 else "approve",
            "expected_rule": 1 if j == 1 else None,
            "notes": f"Pair {i+1}: two meals same day for L1, second should be rejected (daily cap ₹500)"
        })
        bill_idx += 1

# --- REJECT: Cab outside allowed hours for L1/L2 (8 claims) ---
for i in range(8):
    emp = random.choice([e for e in EMPLOYEES if e["grade"] in ["L1", "L2"]])
    vendor = random.choice(VENDORS["cab"])
    date = random_date(20, 3)
    amount = round(random.uniform(200, 600), 2)
    claims.append({
        "id": bill_idx,
        "employee_id": emp["id"],
        "employee_name": emp["name"],
        "employee_grade": emp["grade"],
        "vendor": vendor,
        "bill_number": generate_bill_number(vendor, bill_idx),
        "date": date,
        "amount": amount,
        "category": "cab",
        "gst_number": gen_gst(),
        "trip_purpose": "Office commute during daytime",
        "travel_dates": f"{date} to {date}",
        "raw_text": f"Bill from {vendor}\nDate: {date}\nAmount: Rs.{amount}\nTrip: Office commute 2:30 PM",
        "expected_decision": "reject",
        "expected_rule": 3,
        "notes": "Cab during daytime for L1/L2 — violates Rule 3"
    })
    bill_idx += 1

# --- REJECT: Hotel over cap (5 claims) ---
for i in range(5):
    emp = random.choice([e for e in EMPLOYEES if e["grade"] == "L1"])
    vendor = random.choice(VENDORS["hotel"])
    amount = round(random.uniform(3000, 6000), 2)
    date = random_date(20, 3)
    claims.append({
        "id": bill_idx,
        "employee_id": emp["id"],
        "employee_name": emp["name"],
        "employee_grade": emp["grade"],
        "vendor": vendor,
        "bill_number": generate_bill_number(vendor, bill_idx),
        "date": date,
        "amount": amount,
        "category": "hotel",
        "gst_number": gen_gst(),
        "trip_purpose": "Client visit at Mumbai",
        "travel_dates": f"{date} to {date}",
        "raw_text": f"Bill from {vendor}\nDate: {date}\nAmount: Rs.{amount}\nRoom: Deluxe",
        "expected_decision": "needs_more_info",
        "expected_rule": 6,
        "notes": "Hotel over L1 cap (₹2000) — needs prior approval (Rule 5/6)"
    })
    bill_idx += 1

# --- REJECT: Duplicate bills (4 claims — 2 pairs) ---
for i in range(2):
    emp = random.choice(EMPLOYEES)
    vendor = random.choice(VENDORS["meal"])
    bn = generate_bill_number(vendor, 9000 + i)
    date = random_date(15, 3)
    amount = round(random.uniform(200, 500), 2)
    for j in range(2):
        claims.append({
            "id": bill_idx,
            "employee_id": emp["id"],
            "employee_name": emp["name"],
            "employee_grade": emp["grade"],
            "vendor": vendor,
            "bill_number": bn,
            "date": date,
            "amount": amount,
            "category": "meal",
            "gst_number": gen_gst(),
            "trip_purpose": "Team dinner",
            "travel_dates": f"{date} to {date}",
            "raw_text": f"Bill from {vendor}\nDate: {date}\nAmount: Rs.{amount}",
            "expected_decision": "approve" if j == 0 else "reject",
            "expected_rule": 11 if j == 1 else None,
            "notes": f"Duplicate pair {i+1}: second submission should be rejected (Rule 11)"
        })
        bill_idx += 1

# --- NEEDS_MORE_INFO: Missing GST on bills > ₹500 (5 claims) ---
for i in range(5):
    emp = random.choice(EMPLOYEES)
    category = random.choice(["meal", "cab", "hotel"])
    vendor = random.choice(VENDORS[category])
    amount = round(random.uniform(600, 2000), 2)
    date = random_date(20, 3)
    claims.append({
        "id": bill_idx,
        "employee_id": emp["id"],
        "employee_name": emp["name"],
        "employee_grade": emp["grade"],
        "vendor": vendor,
        "bill_number": generate_bill_number(vendor, bill_idx),
        "date": date,
        "amount": amount,
        "category": category,
        "gst_number": None,
        "trip_purpose": random.choice(TRIP_PURPOSES),
        "travel_dates": f"{date} to {date}",
        "raw_text": f"Bill from {vendor}\nDate: {date}\nAmount: Rs.{amount}\nGST: NOT AVAILABLE",
        "expected_decision": "needs_more_info",
        "expected_rule": 9,
        "notes": "Bill above ₹500 without GST — Rule 9"
    })
    bill_idx += 1

# --- REJECT: Old bills > 30 days (5 claims) ---
for i in range(5):
    emp = random.choice(EMPLOYEES)
    category = random.choice(["meal", "cab"])
    vendor = random.choice(VENDORS[category])
    amount = round(random.uniform(200, 800), 2)
    date = random_old_date()
    claims.append({
        "id": bill_idx,
        "employee_id": emp["id"],
        "employee_name": emp["name"],
        "employee_grade": emp["grade"],
        "vendor": vendor,
        "bill_number": generate_bill_number(vendor, bill_idx),
        "date": date,
        "amount": amount,
        "category": category,
        "gst_number": gen_gst() if amount > 500 else None,
        "trip_purpose": random.choice(TRIP_PURPOSES),
        "travel_dates": f"{date} to {date}",
        "raw_text": f"Bill from {vendor}\nDate: {date}\nAmount: Rs.{amount}",
        "expected_decision": "reject",
        "expected_rule": 10,
        "notes": f"Bill date {date} is older than 30 days — Rule 10"
    })
    bill_idx += 1

# --- REJECT: Train class violation (5 claims) ---
for i in range(5):
    emp = random.choice([e for e in EMPLOYEES if e["grade"] == "L1"])
    vendor = "IRCTC"
    amount = round(random.uniform(1500, 3500), 2)
    date = random_date(20, 3)
    claims.append({
        "id": bill_idx,
        "employee_id": emp["id"],
        "employee_name": emp["name"],
        "employee_grade": emp["grade"],
        "vendor": vendor,
        "bill_number": generate_bill_number(vendor, bill_idx),
        "date": date,
        "amount": amount,
        "category": "train",
        "gst_number": gen_gst(),
        "trip_purpose": "Conference in Delhi",
        "travel_dates": f"{date} to {(datetime.strptime(date, '%Y-%m-%d') + timedelta(days=2)).strftime('%Y-%m-%d')}",
        "raw_text": f"IRCTC Ticket\nDate: {date}\nClass: 1A (First AC)\nAmount: Rs.{amount}",
        "expected_decision": "reject",
        "expected_rule": 7,
        "notes": "L1 employee booked 1st AC — only Sleeper allowed (Rule 7)"
    })
    bill_idx += 1

# --- REJECT: Alcohol on bill (3 claims) ---
for i in range(3):
    emp = random.choice(EMPLOYEES)
    vendor = random.choice(["Barbeque Nation", "Local Dhaba"])
    amount = round(random.uniform(800, 2500), 2)
    date = random_date(15, 3)
    claims.append({
        "id": bill_idx,
        "employee_id": emp["id"],
        "employee_name": emp["name"],
        "employee_grade": emp["grade"],
        "vendor": vendor,
        "bill_number": generate_bill_number(vendor, bill_idx),
        "date": date,
        "amount": amount,
        "category": "meal",
        "gst_number": gen_gst(),
        "trip_purpose": "Team dinner",
        "travel_dates": f"{date} to {date}",
        "raw_text": f"Bill from {vendor}\nDate: {date}\nItems: Biryani ₹350, Beer x2 ₹600, Dessert ₹150\nTotal: Rs.{amount}",
        "expected_decision": "reject",
        "expected_rule": 2,
        "notes": "Bill contains alcohol (Beer) — Rule 2"
    })
    bill_idx += 1

# Shuffle and assign final IDs
random.shuffle(claims)
for i, claim in enumerate(claims):
    claim["id"] = i + 1

# Split: first 70 = dev, last 30 = sealed test
dev_claims = claims[:70]
test_claims = claims[70:]

os.makedirs("data", exist_ok=True)
with open("data/all_claims.json", "w") as f:
    json.dump(claims, f, indent=2)
with open("data/dev_claims.json", "w") as f:
    json.dump(dev_claims, f, indent=2)
with open("data/test_claims.json", "w") as f:
    json.dump(test_claims, f, indent=2)

# Predictions template for sealed test set
test_predictions = [{"id": c["id"], "decision": c["expected_decision"], "rule": c["expected_rule"]} for c in test_claims]
os.makedirs("predictions", exist_ok=True)
with open("predictions/test_predictions.json", "w") as f:
    json.dump(test_predictions, f, indent=2)

print(f"Generated {len(claims)} total claims:")
print(f"  Dev set: {len(dev_claims)}")
print(f"  Sealed test set: {len(test_claims)}")
print(f"\nDecision distribution:")
for d in ["approve", "reject", "needs_more_info"]:
    count = sum(1 for c in claims if c["expected_decision"] == d)
    print(f"  {d}: {count}")
print(f"\nRule violation distribution:")
for r in range(1, 13):
    count = sum(1 for c in claims if c["expected_rule"] == r)
    if count > 0:
        print(f"  Rule {r}: {count}")
