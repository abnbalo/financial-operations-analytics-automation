"""
generate_data.py
----------------
Creates the synthetic FinServe Solutions source data used throughout the project.

Everything here is fictional. Data is generated with a fixed random seed so the
whole project is reproducible: running this script twice gives identical files.

Sources produced (mirroring a typical mixed-source operations estate):
  data/raw/source_system.db          SQLite "core banking" extract: departments, employees
  data/raw/customers.csv             CRM export
  data/raw/transactions_history.csv  Payments platform export (history)
  data/raw/incoming/transactions_<week>.csv   New weekly batch (the "new data" the pipeline picks up)
  data/raw/service_requests.csv      Case-management export
  data/raw/operational_expenses.xlsx Finance workbook
  data/raw/processing_exceptions.csv Exception queue export

Deliberate data-quality problems are injected so the cleaning/validation
pipeline has real work to do: duplicates, missing keys, inconsistent category
spellings, mixed date formats, invalid negative amounts, impossible dates and
missing department codes.

Business "stories" are embedded so the analysis has something to find:
  * North region failure rate is roughly double the other regions, and its
    processing time drifts upward from mid-2026 (simulated platform migration).
  * Customer Service - West consistently misses its SLA target.
  * Fraud reports and complaints escalate far more often than other categories.
  * Technology and third-party services are the fastest-growing cost lines, although unit
    cost per transaction falls because volumes grow faster still.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 20260607
rng = np.random.default_rng(SEED)

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
INCOMING = RAW / "incoming"

START = pd.Timestamp("2025-01-01")
HISTORY_END = pd.Timestamp("2026-12-06 23:59:59")   # history file ends Sunday 6 Dec 2026
BATCH_START = pd.Timestamp("2026-12-07")             # new weekly batch: Mon 7 - Sun 13 Dec 2026
END = pd.Timestamp("2026-12-13 23:59:59")

REGIONS = ["North", "South", "East", "West", "Central"]

N_CUSTOMERS = 10_000
N_TRANSACTIONS = 100_000
N_REQUESTS = 15_000
N_EMPLOYEES = 200
N_EXPENSES = 5_000
N_EXCEPTIONS = 3_000


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def random_dates(n: int, start: pd.Timestamp, end: pd.Timestamp, growth: float = 0.0) -> pd.Series:
    """Random timestamps between start and end. growth>0 skews volume toward later dates
    (approximate month-on-month growth), with a weekday-heavy pattern."""
    span = (end - start).total_seconds()
    u = rng.random(n * 2)
    if growth > 0:
        # inverse-CDF of an exponential ramp
        k = growth * (span / (30.4 * 86400))
        u = np.log1p(u * (np.exp(k) - 1)) / k
    ts = start + pd.to_timedelta(u * span, unit="s")
    ts = pd.Series(ts)
    # thin weekends to ~45% of weekday volume
    keep = (ts.dt.dayofweek < 5) | (rng.random(len(ts)) < 0.45)
    ts = ts[keep].head(n).reset_index(drop=True)
    # business-hours shape
    hours = np.clip(rng.normal(13, 3.2, len(ts)), 0, 23.99)
    ts = ts.dt.normalize() + pd.to_timedelta(hours, unit="h")
    return ts.sort_values().reset_index(drop=True)


def messy_date(ts: pd.Series, share_uk: float = 0.15) -> pd.Series:
    """Format timestamps as ISO strings, but render a share of them as UK dd/mm/yyyy HH:MM."""
    iso = ts.dt.strftime("%Y-%m-%d %H:%M:%S")
    uk = ts.dt.strftime("%d/%m/%Y %H:%M")
    pick = rng.random(len(ts)) < share_uk
    return iso.where(~pick, uk)


def vary_case(values: pd.Series, variants: dict[str, list[str]], share: float) -> pd.Series:
    """Replace a share of clean category values with inconsistent spellings."""
    out = values.copy().astype(object)
    mask = rng.random(len(out)) < share
    for idx in np.flatnonzero(mask):
        v = out.iat[idx]
        if v in variants:
            out.iat[idx] = rng.choice(variants[v])
    return out


# --------------------------------------------------------------------------- #
# Departments (20)
# --------------------------------------------------------------------------- #
dept_rows = []
did = 1
for r in REGIONS:
    dept_rows.append((f"D{did:02d}", f"Payments Operations - {r}", "Payments Operations", r, 30, 15)); did += 1
for r in REGIONS:
    dept_rows.append((f"D{did:02d}", f"Customer Service - {r}", "Customer Service", r, 25, None)); did += 1
central = [
    ("Card Operations", "Card Operations", 18, 12),
    ("Lending Operations", "Lending Operations", 16, 20),
    ("Fraud & Disputes", "Fraud & Disputes", 14, 15),
    ("Compliance", "Compliance", 8, None),
    ("Finance", "Finance", 6, None),
    ("IT Operations", "Technology", 10, None),
    ("Human Resources", "Support Function", 4, None),
    ("Treasury", "Finance", 4, None),
    ("Risk Management", "Compliance", 6, None),
    ("Marketing", "Support Function", 4, None),
]
for name, func, hc, sla in central:
    dept_rows.append((f"D{did:02d}", name, func, "Central", hc, sla)); did += 1

departments = pd.DataFrame(dept_rows, columns=[
    "dept_id", "dept_name", "function", "region", "planned_headcount", "processing_sla_minutes"])
# monthly cost budget roughly proportional to headcount
departments["monthly_budget_gbp"] = (departments["planned_headcount"] * 2_400
                                     * rng.uniform(0.95, 1.10, len(departments))).round(-2)
# service-desk SLA attainment target (only meaningful for Customer Service); 90% for all
departments["sla_target_pct"] = 90.0
PROCESSING_DEPTS = departments.loc[departments["function"].isin(
    ["Payments Operations", "Card Operations", "Lending Operations", "Fraud & Disputes"]), "dept_id"].tolist()
CS_DEPTS = departments.loc[departments["function"] == "Customer Service", "dept_id"].tolist()
dept_region = dict(zip(departments.dept_id, departments.region))

# --------------------------------------------------------------------------- #
# Employees (200), headcount allocated by planned_headcount
# --------------------------------------------------------------------------- #
FIRST = ["Amelia", "Oliver", "Isla", "George", "Ava", "Noah", "Mia", "Leo", "Grace", "Arthur", "Freya",
         "Harry", "Priya", "Mohammed", "Chloe", "Jack", "Zara", "Ethan", "Sofia", "Daniel", "Aisha", "Ryan",
         "Hannah", "Kwame", "Emily", "Tom", "Ruby", "Samuel", "Lily", "Adam", "Yusuf", "Ella", "Ben", "Nia"]
LAST = ["Smith", "Jones", "Taylor", "Brown", "Williams", "Wilson", "Johnson", "Davies", "Patel", "Evans",
        "Thomas", "Khan", "Roberts", "Walker", "Wright", "Hughes", "Edwards", "Green", "Hall", "Okafor",
        "Lewis", "Harris", "Clarke", "Ahmed", "Murray", "Kelly", "Shah", "Morgan", "Cooper", "Reid"]
alloc = departments["planned_headcount"] / departments["planned_headcount"].sum() * N_EMPLOYEES
counts = np.floor(alloc).astype(int)
counts[np.argsort(-(alloc - counts))[: N_EMPLOYEES - counts.sum()]] += 1
emp_dept = np.repeat(departments["dept_id"].values, counts)
employees = pd.DataFrame({
    "employee_id": [f"E{i:04d}" for i in range(1, N_EMPLOYEES + 1)],
    "full_name": [f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(N_EMPLOYEES)],
    "dept_id": emp_dept,
})
roles = []
for d, grp in employees.groupby("dept_id"):
    r = ["Team Leader"] + ["Senior Analyst" if i % 4 == 0 else "Analyst" for i in range(len(grp) - 1)]
    roles.extend(r)
employees = employees.sort_values("dept_id", kind="stable").reset_index(drop=True)
employees["role"] = roles
employees["hire_date"] = (pd.Timestamp("2014-01-01")
                          + pd.to_timedelta(rng.integers(0, 365 * 12, N_EMPLOYEES), unit="D")).strftime("%Y-%m-%d")
employees["fte"] = rng.choice([1.0, 1.0, 1.0, 1.0, 0.8, 0.6], N_EMPLOYEES)
employees = employees.sort_values("employee_id").reset_index(drop=True)
emp_by_dept = employees.groupby("dept_id")["employee_id"].apply(list).to_dict()

# --------------------------------------------------------------------------- #
# Customers (10,000) + dirty duplicates
# --------------------------------------------------------------------------- #
cust = pd.DataFrame({
    "customer_id": [f"C{i:06d}" for i in range(1, N_CUSTOMERS + 1)],
    "segment": rng.choice(["Retail", "Premier", "SME", "Corporate"], N_CUSTOMERS, p=[0.68, 0.14, 0.14, 0.04]),
    "region": rng.choice(REGIONS, N_CUSTOMERS, p=[0.24, 0.22, 0.18, 0.20, 0.16]),
    "join_date": (pd.Timestamp("2012-01-01") + pd.to_timedelta(rng.integers(0, 365 * 14 + 340, N_CUSTOMERS), unit="D")),
    "risk_rating": rng.choice(["Low", "Medium", "High"], N_CUSTOMERS, p=[0.72, 0.23, 0.05]),
    "is_active": rng.choice(["Y", "N"], N_CUSTOMERS, p=[0.93, 0.07]),
})
cust_region = dict(zip(cust.customer_id, cust.region))
cust_out = cust.copy()
cust_out["join_date"] = messy_date(cust_out["join_date"], 0.10).str.slice(0, 10)
cust_out["region"] = vary_case(cust_out["region"], {
    "North": ["north", "NORTH", "North "], "South": ["south", "Sth"], "East": ["east", "EAST"],
    "West": ["west", " West"], "Central": ["central", "CENTRAL"]}, 0.04)
cust_out["segment"] = vary_case(cust_out["segment"], {"SME": ["sme", "Small Business"], "Retail": ["retail"]}, 0.03)
dups = cust_out.sample(120, random_state=SEED)
cust_out = pd.concat([cust_out, dups]).sample(frac=1, random_state=SEED).reset_index(drop=True)

# --------------------------------------------------------------------------- #
# Transactions (100,000)
# --------------------------------------------------------------------------- #
n = N_TRANSACTIONS
txn_ts = random_dates(n, START, END, growth=0.018)
txn_types = rng.choice(["Card Purchase", "Faster Payment", "Direct Debit", "Transfer", "Loan Repayment",
                        "International Payment", "Refund"], n, p=[0.30, 0.24, 0.16, 0.13, 0.07, 0.05, 0.05])
cust_ids = rng.choice(cust["customer_id"].values, n)
regions = np.array([cust_region[c] for c in cust_ids])

# routing: type -> department
proc_dept = np.empty(n, dtype=object)
payops = {r: departments.loc[(departments.function == "Payments Operations") & (departments.region == r), "dept_id"].iat[0]
          for r in REGIONS}
for i, (t, r) in enumerate(zip(txn_types, regions)):
    if t == "Card Purchase":
        proc_dept[i] = "D11" if rng.random() < 0.55 else payops[r]
    elif t == "Loan Repayment":
        proc_dept[i] = "D12"
    elif t == "Refund":
        proc_dept[i] = "D13" if rng.random() < 0.6 else payops[r]
    else:
        proc_dept[i] = payops[r]
# Card operations + lending are Central functions; processing region = customer region

base_amount = {"Card Purchase": (3.6, 0.9), "Faster Payment": (5.2, 1.1), "Direct Debit": (4.2, 0.7),
               "Transfer": (5.8, 1.2), "Loan Repayment": (5.9, 0.5), "International Payment": (7.0, 1.0),
               "Refund": (3.9, 0.9)}
amount = np.array([rng.lognormal(*base_amount[t]) for t in txn_types])
mult = pd.Series(cust_ids).map(dict(zip(cust.customer_id, cust.segment))).map(
    {"Retail": 1.0, "Premier": 2.2, "SME": 3.5, "Corporate": 9.0}).values
amount = np.round(amount * mult, 2)
amount = np.where(txn_types == "Refund", -amount, amount)   # refunds are legitimately negative

# failure probability by region/type/channel with North story
channel = rng.choice(["Mobile", "Online", "Branch", "Phone"], n, p=[0.52, 0.31, 0.11, 0.06])
months_in = ((txn_ts - START).dt.days / 30.4).values
p_fail = np.full(n, 0.016)
p_fail += np.where(txn_types == "International Payment", 0.025, 0)
p_fail += np.where(channel == "Phone", 0.006, 0)
north = regions == "North"
p_fail += np.where(north, 0.020, 0)
# migration problems in North from June 2026 (month ~17)
p_fail += np.where(north & (months_in > 17), 0.018, 0)
u = rng.random(n)
status = np.where(u < p_fail, "Failed", "Completed")
# reversals and pending
status = np.where((status == "Completed") & (rng.random(n) < 0.004), "Reversed", status)
recent = txn_ts > (END - pd.Timedelta(days=3))
status = np.where(recent.values & (rng.random(n) < 0.12) & (status == "Completed"), "Pending", status)

# processing minutes: lognormal, North drifts up after month 17, intl slower
proc_med = np.full(n, 3.4)
proc_med *= np.where(txn_types == "International Payment", 3.2, 1)
proc_med *= np.where(txn_types == "Loan Repayment", 1.8, 1)
proc_med *= np.where(channel == "Branch", 1.5, 1)
proc_med *= np.where(north & (months_in > 17), 1 + 0.09 * (months_in - 17), 1)
proc_med *= np.where(north, 1.15, 1)
proc_minutes = np.round(rng.lognormal(np.log(proc_med), 0.55), 1)
proc_minutes = np.where(status == "Failed", np.round(proc_minutes * 1.8, 1), proc_minutes)
completed_ts = txn_ts + pd.to_timedelta(proc_minutes, unit="m")

emp = np.array([rng.choice(emp_by_dept[d]) for d in proc_dept])

txn = pd.DataFrame({
    "transaction_id": [f"T{i:07d}" for i in range(1, n + 1)],
    "customer_id": cust_ids,
    "txn_timestamp": txn_ts,
    "txn_type": txn_types,
    "channel": channel,
    "amount_gbp": amount,
    "status": status,
    "processing_minutes": proc_minutes,
    "processed_timestamp": completed_ts,
    "processing_dept_id": proc_dept,
    "employee_id": emp,
})
txn.loc[txn.status == "Pending", ["processed_timestamp", "processing_minutes"]] = [pd.NaT, np.nan]
clean_txn = txn.copy()   # kept for exceptions generation

# ---- inject transaction quality problems ----
t = txn.copy()
t["txn_timestamp"] = messy_date(t["txn_timestamp"], 0.12)
t["processed_timestamp"] = t["processed_timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
t["status"] = vary_case(t["status"], {
    "Completed": ["completed", "COMPLETE", "Success", "Completed "],
    "Failed": ["failed", "FAIL", "Declined"], "Pending": ["pending", "In Progress"]}, 0.05)
t["channel"] = vary_case(t["channel"], {
    "Mobile": ["mobile app", "MOBILE", "Mobile App"], "Online": ["online banking", "web", "ONLINE"],
    "Branch": ["branch", "In-Branch"], "Phone": ["telephone", "phone"]}, 0.06)
t.loc[t.sample(frac=0.005, random_state=1).index, "customer_id"] = np.nan              # missing customer
t.loc[t.sample(frac=0.004, random_state=2).index, "processing_dept_id"] = np.nan       # missing department
lc = t.sample(frac=0.002, random_state=3).index
t.loc[lc, "processing_dept_id"] = t.loc[lc, "processing_dept_id"].str.lower()             # bad code case
bad_neg = t[(t.txn_type != "Refund")].sample(140, random_state=4).index                # invalid negatives
t.loc[bad_neg, "amount_gbp"] = -t.loc[bad_neg, "amount_gbp"].abs()
t.loc[t.sample(45, random_state=5).index, "txn_timestamp"] = "2027-02-30 10:00:00"     # impossible date
t.loc[t.sample(35, random_state=6).index, "txn_timestamp"] = "2031-01-15 09:30:00"     # future date
t.loc[t.sample(60, random_state=7).index, "amount_gbp"] = np.nan                       # missing amount
exact_dups = t.sample(650, random_state=8)                                             # exact re-sent rows
id_dups = t.sample(180, random_state=9).copy()                                         # same ID, later re-export
id_dups["status"] = "Completed"
t = pd.concat([t, exact_dups, id_dups]).reset_index(drop=True)
t["_ts_sort"] = pd.to_datetime(t["transaction_id"].str[1:].astype(int), unit="s")
t = t.sort_values("_ts_sort", kind="stable").drop(columns="_ts_sort")

is_batch = pd.to_datetime(txn.set_index("transaction_id")["txn_timestamp"]).reindex(t["transaction_id"]).values >= BATCH_START
hist, batch = t[~is_batch], t[is_batch]

# --------------------------------------------------------------------------- #
# Service requests (15,000)
# --------------------------------------------------------------------------- #
m = N_REQUESTS
opened = random_dates(m, START, END, growth=0.012)
cat = rng.choice(["Account Query", "Card Issue", "Payment Issue", "Complaint", "Fraud Report", "Loan Enquiry"],
                 m, p=[0.30, 0.20, 0.19, 0.15, 0.06, 0.10])
priority = np.where(cat == "Fraud Report", "Critical",
           np.where(cat == "Complaint", rng.choice(["High", "Medium"], m, p=[0.6, 0.4]),
                    rng.choice(["High", "Medium", "Low"], m, p=[0.15, 0.50, 0.35])))
SLA_HOURS = {"Critical": 4, "High": 24, "Medium": 48, "Low": 72}
sla = np.array([SLA_HOURS[p] for p in priority])
req_cust = rng.choice(cust["customer_id"].values, m)
req_region = np.array([cust_region[c] for c in req_cust])
cs_by_region = {dept_region[d]: d for d in CS_DEPTS}
req_dept = np.array([cs_by_region[r] for r in req_region])
req_emp = np.array([rng.choice(emp_by_dept[d]) for d in req_dept])
# resolution time relative to SLA: West slow; complaints & fraud slower; improving slightly over time
ratio_med = np.full(m, 0.40)
ratio_med *= np.where(req_region == "West", 1.55, 1)
ratio_med *= np.where(req_region == "North", 1.12, 1)
ratio_med *= np.where(cat == "Complaint", 1.35, 1)
ratio_med *= np.where(cat == "Fraud Report", 1.30, 1)
mo = ((opened - START).dt.days / 30.4).values
ratio_med *= (1.05 - 0.006 * mo)
res_hours = sla * rng.lognormal(np.log(ratio_med), 0.55)
res_hours = np.round(res_hours, 2)
resolved_ts = opened + pd.to_timedelta(res_hours, unit="h")
is_open = resolved_ts > END
escalate_p = np.where(cat == "Complaint", 0.22, np.where(cat == "Fraud Report", 0.30, 0.04))
escalate_p = escalate_p + np.where(res_hours > sla, 0.15, 0)
escalated = np.where(rng.random(m) < escalate_p, "Y", "N")
# CSAT: worse when SLA breached / escalated; ~55% response rate
csat_mu = 4.55 - 1.2 * (res_hours > sla) - 0.6 * (escalated == "Y") - 0.25 * (cat == "Complaint")
csat = np.clip(np.round(rng.normal(csat_mu, 0.75)), 1, 5)
csat = np.where((rng.random(m) < 0.55) & ~is_open, csat, np.nan)

req = pd.DataFrame({
    "request_id": [f"SR{i:06d}" for i in range(1, m + 1)],
    "customer_id": req_cust,
    "opened_at": opened.dt.strftime("%Y-%m-%d %H:%M:%S"),
    "resolved_at": pd.Series(resolved_ts).dt.strftime("%Y-%m-%d %H:%M:%S").where(~is_open, None),
    "category": cat,
    "priority": priority,
    "channel": rng.choice(["Phone", "Chat", "Email", "Branch"], m, p=[0.38, 0.34, 0.20, 0.08]),
    "dept_id": req_dept,
    "assigned_employee_id": req_emp,
    "status": np.where(is_open, rng.choice(["Open", "In Progress"], m), "Resolved"),
    "escalated": escalated,
    "csat_score": csat,
})
req["category"] = vary_case(req["category"], {"Complaint": ["complaint", "Complaints", "COMPLAINT"],
                                               "Card Issue": ["card issue", "Card Problem"],
                                               "Fraud Report": ["fraud", "Fraud"]}, 0.05)
req["opened_at"] = messy_date(pd.Series(opened), 0.10)
req.loc[req.sample(40, random_state=11).index, "customer_id"] = np.nan
# resolved before opened (system clock / backdating error)
bad = req[req.resolved_at.notna()].sample(30, random_state=12).index
req.loc[bad, "resolved_at"] = (pd.to_datetime(req.loc[bad, "opened_at"], format="mixed", dayfirst=True)
                               - pd.Timedelta(hours=5)).dt.strftime("%Y-%m-%d %H:%M:%S")
req = pd.concat([req, req.sample(90, random_state=13)]).reset_index(drop=True)

# --------------------------------------------------------------------------- #
# Operational expenses (5,000) -> Excel
# --------------------------------------------------------------------------- #
k = N_EXPENSES
# Ledger structure: one recurring line per department x month x category (invoices/payroll journals),
# plus ad hoc purchases to reach the target row count.
months = pd.date_range(START, "2026-11-01", freq="MS")
CATS = ["Staff Costs", "Technology", "Premises", "Third-Party Services", "Training", "Travel"]
base = {"Staff Costs": 470000, "Technology": 78000, "Premises": 62000, "Third-Party Services": 82000,
        "Training": 11000, "Travel": 7000}
monthly_growth = {"Technology": 0.025, "Third-Party Services": 0.022}   # others ~0.4%/month
hc = departments.set_index("dept_id")["planned_headcount"]
rec = pd.MultiIndex.from_product([departments["dept_id"], months, CATS], names=["dept", "month", "cat"]).to_frame(index=False)
emo_r = ((rec["month"] - START).dt.days / 30.4).values
g = np.array([1 + monthly_growth.get(c, 0.004) * m for c, m in zip(rec["cat"], emo_r)])
rec_amt = rec["cat"].map(base).values * (hc.reindex(rec["dept"]).values / hc.sum()) * g * rng.lognormal(0, 0.08, len(rec))
# Fraud & Disputes and North Payments carry extra third-party/remediation cost
rec_amt = np.where(rec["dept"].isin(["D13", "D01"]) & (rec["cat"] == "Third-Party Services"), rec_amt * 1.8, rec_amt)
rec_dates = rec["month"] + pd.to_timedelta(rng.integers(0, 27, len(rec)), unit="D")
n_adhoc = k - len(rec)
adhoc_dates = random_dates(n_adhoc, START, pd.Timestamp("2026-11-30 23:59:59"))
adhoc_dept = rng.choice(departments["dept_id"].values, n_adhoc, p=(hc / hc.sum()).values)
adhoc_cat = rng.choice(["Technology", "Third-Party Services", "Training", "Travel", "Premises"], n_adhoc, p=[0.3, 0.3, 0.15, 0.15, 0.1])
adhoc_amt = np.array([base[c] for c in adhoc_cat]) * 0.012 * rng.lognormal(0, 0.6, n_adhoc)
exp_dates = pd.concat([pd.Series(rec_dates), adhoc_dates], ignore_index=True)
exp_dept = np.concatenate([rec["dept"].values, adhoc_dept])
exp_cat = np.concatenate([rec["cat"].values, adhoc_cat])
exp_amt = np.round(np.concatenate([rec_amt, adhoc_amt]), 2)
order = np.argsort(exp_dates.values, kind="stable")
exp_dates, exp_dept, exp_cat, exp_amt = exp_dates.iloc[order].reset_index(drop=True), exp_dept[order], exp_cat[order], exp_amt[order]
expenses = pd.DataFrame({
    "Expense ID": [f"X{i:05d}" for i in range(1, k + 1)],
    "Department": exp_dept,
    "Expense Date": exp_dates.dt.date,
    "Category": exp_cat,
    "Amount (GBP)": exp_amt,
    "Supplier Type": np.where(np.isin(exp_cat, ["Staff Costs"]), "Internal", rng.choice(["Contracted", "Ad hoc"], k)),
    "Approved By": rng.choice(["Finance BP", "Dept Head", "COO Office"], k, p=[0.5, 0.4, 0.1]),
})
expenses["Department"] = vary_case(expenses["Department"], {d: [d.lower(), d.replace("D", "D-"), " " + d] for d in departments.dept_id}, 0.04)
expenses.loc[expenses.sample(25, random_state=14).index, "Department"] = None
expenses.loc[expenses.sample(15, random_state=15).index, "Amount (GBP)"] = None
expenses = pd.concat([expenses, expenses.sample(40, random_state=16)]).sort_values("Expense ID").reset_index(drop=True)

# --------------------------------------------------------------------------- #
# Processing exceptions (3,000) - linked to failed / slow transactions
# --------------------------------------------------------------------------- #
failed = clean_txn[clean_txn.status.isin(["Failed", "Reversed"])]
slow = clean_txn[(clean_txn.status == "Completed")].nlargest(6000, "processing_minutes")
n_fail = min(len(failed), 2100)
pool = pd.concat([failed.sample(n_fail, random_state=17), slow.sample(N_EXCEPTIONS - n_fail, random_state=18)])
etype_failed = rng.choice(["System Timeout", "Validation Error", "Insufficient Funds", "Fraud Hold", "Duplicate Submission"],
                          n_fail, p=[0.30, 0.22, 0.25, 0.15, 0.08])
etype_slow = rng.choice(["Manual Review", "Fraud Hold", "System Timeout"], N_EXCEPTIONS - n_fail, p=[0.6, 0.25, 0.15])
etype = np.concatenate([etype_failed, etype_slow])
# North exceptions skew to System Timeout after migration
pool_region = pool["customer_id"].map(cust_region).values
pool_month = ((pool["txn_timestamp"] - START).dt.days / 30.4).values
swap = (pool_region == "North") & (pool_month > 17) & (rng.random(N_EXCEPTIONS) < 0.45)
etype = np.where(swap, "System Timeout", etype)
sev = np.where(np.isin(etype, ["Fraud Hold"]), "High",
               np.where(etype == "System Timeout", rng.choice(["High", "Medium"], N_EXCEPTIONS), rng.choice(["Medium", "Low"], N_EXCEPTIONS)))
raised = pool["txn_timestamp"].values + pd.to_timedelta(rng.uniform(1, 30, N_EXCEPTIONS), unit="m")
res_h = rng.lognormal(np.log(np.where(sev == "High", 3, 10)), 0.8)
resolved = pd.Series(raised) + pd.to_timedelta(res_h, unit="h")
exc = pd.DataFrame({
    "exception_id": [f"EX{i:05d}" for i in range(1, N_EXCEPTIONS + 1)],
    "transaction_id": pool["transaction_id"].values,
    "raised_at": pd.Series(raised).dt.strftime("%Y-%m-%d %H:%M:%S"),
    "exception_type": etype,
    "severity": sev,
    "dept_id": pool["processing_dept_id"].values,
    "resolved_at": resolved.dt.strftime("%Y-%m-%d %H:%M:%S").where(resolved < END, None),
    "root_cause_note": "",
}).sort_values("raised_at").reset_index(drop=True)
exc["exception_id"] = [f"EX{i:05d}" for i in range(1, len(exc) + 1)]
exc.loc[exc.sample(20, random_state=19).index, "transaction_id"] = "T9999" + pd.Series(range(20)).astype(str).str.zfill(3).values  # orphans
exc = pd.concat([exc, exc.sample(25, random_state=20)]).reset_index(drop=True)

# --------------------------------------------------------------------------- #
# Write sources
# --------------------------------------------------------------------------- #
RAW.mkdir(parents=True, exist_ok=True)
INCOMING.mkdir(parents=True, exist_ok=True)
for f in list(INCOMING.glob("*.csv")) + list((RAW / "archive").glob("*.csv")):
    f.unlink()

db = RAW / "source_system.db"
if db.exists():
    db.unlink()
with sqlite3.connect(db) as con:
    departments.to_sql("departments", con, index=False)
    employees.to_sql("employees", con, index=False)

cust_out.to_csv(RAW / "customers.csv", index=False)
hist.to_csv(RAW / "transactions_history.csv", index=False)
batch.to_csv(INCOMING / "transactions_2026-12-07_to_2026-12-13.csv", index=False)
req.to_csv(RAW / "service_requests.csv", index=False)
with pd.ExcelWriter(RAW / "operational_expenses.xlsx", engine="openpyxl") as xw:
    expenses.to_excel(xw, sheet_name="Expenses", index=False)
exc.to_csv(RAW / "processing_exceptions.csv", index=False)

print("Raw sources written to", RAW)
for name, df in [("departments", departments), ("employees", employees), ("customers", cust_out),
                 ("transactions_history", hist), ("transactions_batch", batch), ("service_requests", req),
                 ("operational_expenses", expenses), ("processing_exceptions", exc)]:
    print(f"  {name:<24}{len(df):>8,} rows")
