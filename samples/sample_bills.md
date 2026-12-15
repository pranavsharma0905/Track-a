# Sample bills

Five bills to paste into the app, each with the result to expect.

**Live demo:** https://claimguard-ai-n9n9.onrender.com/ (the first load can take about a minute)

1. Log in with the account shown above the bill. Every password is `pass123`.
2. Paste the bill into **Bill text** and click **Analyze claim**.
3. Check the decision, the rule and the reason. **Rules retrieved for this bill** shows which rules were checked.

| Bill | Employee | Expected result |
|---|---|---|
| [1](#bill-1-approve) | Priya Sharma, L1 | Approve |
| [2](#bill-2-reject-rule-3) | Rahul Verma, L1 | Reject, Rule 3 |
| [3](#bill-3-needs-more-info-rule-6) | Ananya Reddy, L1 | Needs more info, Rule 6 |
| [4](#bill-4-reject-rule-2) | Vikram Singh, L2 | Reject, Rule 2 |
| [5](#bill-5-needs-more-info-rule-9) | Deepa Menon, L2 | Needs more info, Rule 9 |

> **Someone may have submitted these bills before you.** Bills 1, 2 and 4 are then rejected as duplicates under Rule 11, which is correct. To see the result listed here, change the bill number. For Bill 1, also change the date to another recent day, because a second meal on the same day goes over the daily cap.

## Bill 1: Approve

Log in as `employee1` (Priya Sharma, L1).

```
Swiggy Order
Bill No: SWG-2026-DEMO1
Date: 2026-12-15
Items: Chicken Biryani ₹250, Naan ₹50, Lassi ₹80
Total: Rs.380
GST: 33ABCDE1234F1ZM
Purpose: Team lunch
```

**Why:** ₹380 is within the L1 daily meal cap of ₹500.

## Bill 2: Reject, Rule 3

Log in as `employee2` (Rahul Verma, L1).

```
Ola Cabs
Bill No: OLA-2026-DEMO2
Date: 2026-12-15
Amount: Rs.550
Trip: Office commute at 3:00 PM
GST: 29XYZAB5678C1ZM
Purpose: Office to client site
```

**Why:** L1 employees can claim cabs only after 9 PM or for airport trips.

## Bill 3: Needs more info, Rule 6

Log in as `employee3` (Ananya Reddy, L1).

```
Hotel Sunrise
Bill No: HS-2026-DEMO3
Date: 2026-12-14
Amount: Rs.3500 per night
1 night stay
GST: 27MNOPQ9012R1ZM
Purpose: Client visit at Mumbai
```

**Why:** ₹3,500 is above the L1 cap of ₹2,000 per night, and the bill shows no prior approval.

## Bill 4: Reject, Rule 2

Log in as `admin1`, open **Submit claim** and choose **Vikram Singh (L2)** as the employee.

```
Barbeque Nation
Bill No: BBQ-2026-DEMO4
Date: 2026-12-15
Items: Paneer Tikka ₹350, 2x Beer ₹400, Dessert ₹150
Total: Rs.900
GST: 29ABCXY7890D1ZM
Purpose: Team dinner
```

**Why:** the bill includes beer, and alcohol is never reimbursed.

## Bill 5: Needs more info, Rule 9

Log in as `admin1`, open **Submit claim** and choose **Deepa Menon (L2)** as the employee.

```
Local Restaurant
Bill No: LR-2026-DEMO5
Date: 2026-12-15
Items: Lunch thali x2
Total: Rs.650
Purpose: Client lunch meeting
```

**Why:** bills above ₹500 need a GST number, and this one has none.
