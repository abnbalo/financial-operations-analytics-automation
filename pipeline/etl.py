"""
etl.py - FinServe automated ETL pipeline
=========================================
Stage 1  Extract    CSV files, an Excel workbook and a SQL database (SQLite source system)
Stage 2  Clean      de-duplicate, standardise dates/categories/codes, handle missing values
Stage 3  Validate   apply documented business rules; reject, correct or flag records
Stage 4  Transform  derive KPI fields (SLA flags, resolution times, week/month keys)
Stage 5  Load       load the DuckDB warehouse (sql/01_schema.sql) and build KPI views
Stage 6  Export     write Tableau-ready CSV extracts and a data-quality summary

Every rule has an ID (TXN-01, SR-03 ...) matching docs/06_data_quality_report.md.
Every rejected/corrected/flagged record is written to the etl_dq_issues table and
to data/rejected/, so nothing disappears silently.

This module mirrors the KNIME workflow node-for-node (see docs/knime_build_guide.md).
"""
from __future__ import annotations

import hashlib
import logging
import shutil
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
INCOMING = RAW / "incoming"
ARCHIVE = RAW / "archive"
CLEAN = ROOT / "data" / "clean"
REJECTED = ROOT / "data" / "rejected"
TABLEAU = ROOT / "data" / "tableau"
WAREHOUSE = ROOT / "data" / "warehouse" / "finserve.duckdb"
SQL = ROOT / "sql"

# Data is considered "as at" the end of the latest batch; anything later is a future-dated error.
DATA_AS_AT = pd.Timestamp("2026-12-13 23:59:59")

log = logging.getLogger("finserve.etl")

# --------------------------------------------------------------------------- #
# Standardisation maps (documented in docs/05_etl_workflow.md)
# --------------------------------------------------------------------------- #
STATUS_MAP = {"completed": "Completed", "complete": "Completed", "success": "Completed",
              "failed": "Failed", "fail": "Failed", "declined": "Failed",
              "pending": "Pending", "in progress": "Pending", "reversed": "Reversed"}
CHANNEL_MAP = {"mobile": "Mobile", "mobile app": "Mobile", "online": "Online", "online banking": "Online",
               "web": "Online", "branch": "Branch", "in-branch": "Branch", "phone": "Phone", "telephone": "Phone"}
REGION_MAP = {"north": "North", "south": "South", "sth": "South", "east": "East", "west": "West", "central": "Central"}
SEGMENT_MAP = {"retail": "Retail", "premier": "Premier", "sme": "SME", "small business": "SME", "corporate": "Corporate"}
CATEGORY_MAP = {"complaint": "Complaint", "complaints": "Complaint", "card issue": "Card Issue",
                "card problem": "Card Issue", "fraud": "Fraud Report", "fraud report": "Fraud Report",
                "account query": "Account Query", "payment issue": "Payment Issue", "loan enquiry": "Loan Enquiry"}
SLA_HOURS = {"Critical": 4, "High": 24, "Medium": 48, "Low": 72}


@dataclass
class RunContext:
    run_id: str
    issues: list = field(default_factory=list)
    rejected: dict = field(default_factory=dict)
    stage_seconds: dict = field(default_factory=dict)
    rows_in: dict = field(default_factory=dict)
    rows_out: dict = field(default_factory=dict)
    files: list = field(default_factory=list)

    def issue(self, table: str, ids, rule_id: str, rule_name: str, action: str, detail: str = ""):
        ids = list(ids)
        if ids:
            self.issues.append(pd.DataFrame({"run_id": self.run_id, "source_table": table, "record_id": ids,
                                             "rule_id": rule_id, "rule_name": rule_name, "action": action,
                                             "detail": detail}))
            log.info("  %-7s %-42s %-9s %6d", rule_id, rule_name, action, len(ids))

    def reject(self, table: str, df: pd.DataFrame, rule_id: str):
        if len(df):
            self.rejected.setdefault(table, []).append(df.assign(rejected_rule=rule_id))


def _std(series: pd.Series, mapping: dict) -> pd.Series:
    """Trim, lower-case and map category spellings to the canonical value."""
    key = series.astype("string").str.strip().str.lower()
    return key.map(mapping).fillna(series.astype("string").str.strip())


def _parse_dt(series: pd.Series) -> pd.Series:
    """Parse ISO (yyyy-mm-dd) and UK (dd/mm/yyyy) timestamps; invalid values become NaT."""
    s = series.astype("string").str.strip()
    iso = pd.to_datetime(s.where(s.str.match(r"^\d{4}-"), None), format="%Y-%m-%d %H:%M:%S", errors="coerce")
    iso_d = pd.to_datetime(s.where(s.str.match(r"^\d{4}-\d{2}-\d{2}$"), None), format="%Y-%m-%d", errors="coerce")
    uk = pd.to_datetime(s.where(s.str.match(r"^\d{2}/"), None), format="%d/%m/%Y %H:%M", errors="coerce")
    uk_d = pd.to_datetime(s.where(s.str.match(r"^\d{2}/\d{2}/\d{4}$"), None), format="%d/%m/%Y", errors="coerce")
    return iso.fillna(iso_d).fillna(uk).fillna(uk_d)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


# --------------------------------------------------------------------------- #
# Stage 1: Extract
# --------------------------------------------------------------------------- #
def extract(ctx: RunContext) -> dict[str, pd.DataFrame]:
    src = {}
    with sqlite3.connect(RAW / "source_system.db") as con:            # SQL database source
        src["departments"] = pd.read_sql("SELECT * FROM departments", con)
        src["employees"] = pd.read_sql("SELECT * FROM employees", con)
    ctx.files.append({"file": "source_system.db", "sha256": _sha(RAW / "source_system.db")})

    src["customers"] = pd.read_csv(RAW / "customers.csv", dtype=str)
    txn_files = [RAW / "transactions_history.csv"] + sorted(ARCHIVE.glob("transactions_*.csv")) \
        + sorted(INCOMING.glob("transactions_*.csv"))
    parts = []
    for f in txn_files:
        part = pd.read_csv(f, dtype=str)
        part["_source_file"] = f.name
        parts.append(part)
        ctx.files.append({"file": f.name, "rows": len(part), "sha256": _sha(f)})
    src["transactions"] = pd.concat(parts, ignore_index=True)
    src["service_requests"] = pd.read_csv(RAW / "service_requests.csv", dtype=str)
    src["expenses"] = pd.read_excel(RAW / "operational_expenses.xlsx", sheet_name="Expenses", dtype=str)  # Excel source
    src["exceptions"] = pd.read_csv(RAW / "processing_exceptions.csv", dtype=str)
    for name in ["customers.csv", "service_requests.csv", "operational_expenses.xlsx", "processing_exceptions.csv"]:
        ctx.files.append({"file": name, "sha256": _sha(RAW / name)})

    for k, v in src.items():
        ctx.rows_in[k] = len(v)
        log.info("  extracted %-18s %8d rows", k, len(v))
    return src


# --------------------------------------------------------------------------- #
# Stages 2-4: Clean, validate, transform (per table)
# --------------------------------------------------------------------------- #
def build_departments(src, ctx):
    d = src["departments"].copy()
    d["planned_headcount"] = d["planned_headcount"].astype(int)
    d["processing_sla_minutes"] = pd.to_numeric(d["processing_sla_minutes"], errors="coerce").astype("Int64")
    return d


def build_employees(src, ctx):
    e = src["employees"].copy()
    e["hire_date"] = pd.to_datetime(e["hire_date"]).dt.date
    e["fte"] = e["fte"].astype(float)
    return e


def build_customers(src, ctx):
    c = src["customers"].copy()
    n0 = len(c)
    c = c.drop_duplicates()
    ctx.issue("customers", [""] * (n0 - len(c)), "CUS-01", "Exact duplicate customer row", "removed")
    dup = c.duplicated("customer_id", keep="first")
    ctx.issue("customers", c.loc[dup, "customer_id"], "CUS-02", "Duplicate customer_id", "removed")
    c = c[~dup]
    before_r, before_s = c["region"].copy(), c["segment"].copy()
    c["region"] = _std(c["region"], REGION_MAP)
    c["segment"] = _std(c["segment"], SEGMENT_MAP)
    changed = (before_r != c["region"]) | (before_s != c["segment"])
    ctx.issue("customers", c.loc[changed, "customer_id"], "CUS-03", "Inconsistent region/segment spelling", "corrected")
    c["join_date"] = _parse_dt(c["join_date"]).dt.date
    c["is_active"] = c["is_active"].eq("Y")
    return c


def build_transactions(src, ctx, depts, employees, customers):
    t = src["transactions"].copy()
    tbl = "transactions"

    # TXN-01 exact duplicates (same row re-sent)
    n0 = len(t)
    cols = [c for c in t.columns if c != "_source_file"]
    exact = t.duplicated(cols, keep="first")
    ctx.issue(tbl, t.loc[exact, "transaction_id"], "TXN-01", "Exact duplicate row", "removed")
    t = t[~exact]
    # TXN-02 duplicate transaction_id with different content -> keep latest export (last occurrence)
    iddup = t.duplicated("transaction_id", keep="last")
    ctx.issue(tbl, t.loc[iddup, "transaction_id"], "TXN-02", "Duplicate transaction_id (kept latest)", "removed")
    t = t[~iddup]

    # Standardise
    t["status_raw"] = t["status"]
    t["status"] = _std(t["status"], STATUS_MAP)
    t["channel_raw"] = t["channel"]
    t["channel"] = _std(t["channel"], CHANNEL_MAP)
    fixed = (t["status_raw"] != t["status"]) | (t["channel_raw"] != t["channel"])
    ctx.issue(tbl, t.loc[fixed, "transaction_id"], "TXN-09", "Inconsistent status/channel category", "corrected")
    t["txn_timestamp"] = _parse_dt(t["txn_timestamp"])
    t["processed_timestamp"] = _parse_dt(t["processed_timestamp"])
    t["amount_gbp"] = pd.to_numeric(t["amount_gbp"], errors="coerce")
    t["processing_minutes"] = pd.to_numeric(t["processing_minutes"], errors="coerce")

    # TXN-05 invalid / unparseable date -> reject
    bad = t["txn_timestamp"].isna()
    ctx.issue(tbl, t.loc[bad, "transaction_id"], "TXN-05", "Invalid transaction date", "rejected")
    ctx.reject(tbl, t[bad], "TXN-05"); t = t[~bad]
    # TXN-06 future-dated -> reject
    fut = t["txn_timestamp"] > DATA_AS_AT
    ctx.issue(tbl, t.loc[fut, "transaction_id"], "TXN-06", "Future-dated transaction", "rejected")
    ctx.reject(tbl, t[fut], "TXN-06"); t = t[~fut]
    # TXN-08 missing amount -> reject
    noamt = t["amount_gbp"].isna()
    ctx.issue(tbl, t.loc[noamt, "transaction_id"], "TXN-08", "Missing amount", "rejected")
    ctx.reject(tbl, t[noamt], "TXN-08"); t = t[~noamt]
    # TXN-04 negative amount only valid for refunds (business rule BR-07)
    neg = (t["amount_gbp"] < 0) & (t["txn_type"] != "Refund")
    ctx.issue(tbl, t.loc[neg, "transaction_id"], "TXN-04", "Negative amount on non-refund", "rejected")
    ctx.reject(tbl, t[neg], "TXN-04"); t = t[~neg]
    posref = (t["amount_gbp"] > 0) & (t["txn_type"] == "Refund")
    ctx.issue(tbl, t.loc[posref, "transaction_id"], "TXN-10", "Positive amount on refund", "flagged")

    # TXN-07 department: standardise code case; impute missing from employee's department
    t["processing_dept_id"] = t["processing_dept_id"].astype("string").str.strip().str.upper()
    emp_dept = employees.set_index("employee_id")["dept_id"]
    miss = t["processing_dept_id"].isna() | ~t["processing_dept_id"].isin(depts["dept_id"])
    t.loc[miss, "processing_dept_id"] = t.loc[miss, "employee_id"].map(emp_dept)
    ctx.issue(tbl, t.loc[miss, "transaction_id"], "TXN-07", "Missing/invalid department (imputed from employee)", "corrected")
    still = t["processing_dept_id"].isna()
    ctx.issue(tbl, t.loc[still, "transaction_id"], "TXN-07b", "Department could not be imputed", "rejected")
    ctx.reject(tbl, t[still], "TXN-07b"); t = t[~still]

    # TXN-03 missing / unknown customer -> keep for operational volume, flag
    nocust = t["customer_id"].isna() | ~t["customer_id"].isin(customers["customer_id"])
    ctx.issue(tbl, t.loc[nocust, "transaction_id"], "TXN-03", "Missing customer_id", "flagged")
    t["dq_flags"] = np.where(nocust, "TXN-03", None)
    t["dq_flags"] = np.where(posref, (t["dq_flags"].fillna("") + ";TXN-10").str.strip(";"), t["dq_flags"])

    # Transform
    dept = depts.set_index("dept_id")
    cust_region = customers.set_index("customer_id")["region"]
    t["region"] = t["processing_dept_id"].map(dept["region"])
    central = t["region"].eq("Central")
    t.loc[central, "region"] = t.loc[central, "customer_id"].map(cust_region)
    t["region"] = t["region"].fillna("Unknown")
    t["txn_date"] = t["txn_timestamp"].dt.date
    t["week_start"] = (t["txn_timestamp"].dt.normalize() - pd.to_timedelta(t["txn_timestamp"].dt.dayofweek, unit="D")).dt.date
    t["month_start"] = t["txn_timestamp"].dt.to_period("M").dt.start_time.dt.date
    t["is_failed"] = t["status"].eq("Failed")
    sla = t["processing_dept_id"].map(dept["processing_sla_minutes"]).astype(float)
    t["within_sla"] = np.where(t["status"].eq("Pending"), None, t["processing_minutes"] <= sla)
    t["amount_gbp"] = t["amount_gbp"].round(2)
    cols = ["transaction_id", "customer_id", "txn_timestamp", "txn_date", "week_start", "month_start", "txn_type",
            "channel", "amount_gbp", "status", "processing_minutes", "processed_timestamp", "processing_dept_id",
            "employee_id", "region", "is_failed", "within_sla", "dq_flags"]
    return t[cols].sort_values("txn_timestamp").reset_index(drop=True)


def build_service_requests(src, ctx, depts, customers):
    r = src["service_requests"].copy()
    tbl = "service_requests"
    n0 = len(r)
    exact = r.duplicated(keep="first")
    ctx.issue(tbl, r.loc[exact, "request_id"], "SR-01", "Exact duplicate row", "removed")
    r = r[~exact]
    before = r["category"].copy()
    r["category"] = _std(r["category"], CATEGORY_MAP)
    ctx.issue(tbl, r.loc[before != r["category"], "request_id"], "SR-02", "Inconsistent category spelling", "corrected")
    r["opened_at"] = _parse_dt(r["opened_at"])
    r["resolved_at"] = _parse_dt(r["resolved_at"])
    bad_open = r["opened_at"].isna()
    ctx.issue(tbl, r.loc[bad_open, "request_id"], "SR-05", "Invalid opened date", "rejected")
    ctx.reject(tbl, r[bad_open], "SR-05"); r = r[~bad_open]

    nocust = r["customer_id"].isna()
    ctx.issue(tbl, r.loc[nocust, "request_id"], "SR-03", "Missing customer_id", "flagged")
    neg = r["resolved_at"].notna() & (r["resolved_at"] < r["opened_at"])
    ctx.issue(tbl, r.loc[neg, "request_id"], "SR-04", "Resolved before opened (excluded from SLA)", "flagged")
    r["dq_flags"] = np.select([nocust & neg, nocust, neg], ["SR-03;SR-04", "SR-03", "SR-04"], default=None)
    r.loc[r["dq_flags"].eq("None"), "dq_flags"] = None

    r["is_open"] = r["status"].ne("Resolved")
    r["escalated"] = r["escalated"].eq("Y")
    r["sla_hours"] = r["priority"].map(SLA_HOURS).astype(int)
    hrs = (r["resolved_at"] - r["opened_at"]).dt.total_seconds() / 3600
    r["resolution_hours"] = hrs.where(~neg & r["resolved_at"].notna()).round(2)
    r["sla_met"] = np.where(r["resolution_hours"].isna(), None, r["resolution_hours"] <= r["sla_hours"])
    r["csat_score"] = pd.to_numeric(r["csat_score"], errors="coerce").astype("Int64")
    r["region"] = r["dept_id"].map(depts.set_index("dept_id")["region"])
    r["opened_date"] = r["opened_at"].dt.date
    r["week_start"] = (r["opened_at"].dt.normalize() - pd.to_timedelta(r["opened_at"].dt.dayofweek, unit="D")).dt.date
    r["month_start"] = r["opened_at"].dt.to_period("M").dt.start_time.dt.date
    cols = ["request_id", "customer_id", "opened_at", "resolved_at", "opened_date", "week_start", "month_start",
            "category", "priority", "channel", "dept_id", "region", "assigned_employee_id", "status", "is_open",
            "escalated", "sla_hours", "resolution_hours", "sla_met", "csat_score", "dq_flags"]
    return r[cols].sort_values("opened_at").reset_index(drop=True)


def build_expenses(src, ctx, depts):
    x = src["expenses"].rename(columns={"Expense ID": "expense_id", "Department": "dept_id",
                                        "Expense Date": "expense_date", "Category": "category",
                                        "Amount (GBP)": "amount_gbp", "Supplier Type": "supplier_type",
                                        "Approved By": "approved_by"})
    tbl = "expenses"
    exact = x.duplicated(keep="first")
    ctx.issue(tbl, x.loc[exact, "expense_id"], "EXP-01", "Exact duplicate row", "removed")
    x = x[~exact]
    raw = x["dept_id"].copy()
    x["dept_id"] = x["dept_id"].astype("string").str.strip().str.upper().str.replace("-", "", regex=False)
    ctx.issue(tbl, x.loc[raw.notna() & (raw != x["dept_id"]), "expense_id"], "EXP-02", "Department code format", "corrected")
    nodept = x["dept_id"].isna() | ~x["dept_id"].isin(depts["dept_id"])
    ctx.issue(tbl, x.loc[nodept, "expense_id"], "EXP-03", "Missing department (cannot allocate cost)", "rejected")
    ctx.reject(tbl, x[nodept], "EXP-03"); x = x[~nodept]
    x["amount_gbp"] = pd.to_numeric(x["amount_gbp"], errors="coerce")
    noamt = x["amount_gbp"].isna()
    ctx.issue(tbl, x.loc[noamt, "expense_id"], "EXP-04", "Missing amount", "rejected")
    ctx.reject(tbl, x[noamt], "EXP-04"); x = x[~noamt]
    x["expense_date"] = pd.to_datetime(x["expense_date"].str.slice(0, 10))
    x["month_start"] = x["expense_date"].dt.to_period("M").dt.start_time.dt.date
    x["expense_date"] = x["expense_date"].dt.date
    return x[["expense_id", "dept_id", "expense_date", "month_start", "category", "amount_gbp",
              "supplier_type", "approved_by"]].reset_index(drop=True)


def build_exceptions(src, ctx, txn):
    e = src["exceptions"].copy()
    tbl = "exceptions"
    exact = e.duplicated(keep="first")
    ctx.issue(tbl, e.loc[exact, "exception_id"], "EXC-01", "Exact duplicate row", "removed")
    e = e[~exact]
    orphan = ~e["transaction_id"].isin(txn["transaction_id"])
    ctx.issue(tbl, e.loc[orphan, "exception_id"], "EXC-02", "Orphan exception (no matching transaction)", "rejected")
    ctx.reject(tbl, e[orphan], "EXC-02"); e = e[~orphan]
    e["raised_at"] = _parse_dt(e["raised_at"])
    e["resolved_at"] = _parse_dt(e["resolved_at"])
    e["hours_to_resolve"] = ((e["resolved_at"] - e["raised_at"]).dt.total_seconds() / 3600).round(2)
    e["dept_id"] = e["dept_id"].astype("string").str.upper()
    e.loc[~e["dept_id"].isin(txn["processing_dept_id"].unique()), "dept_id"] = None
    e["dept_id"] = e["dept_id"].fillna(e["transaction_id"].map(txn.set_index("transaction_id")["processing_dept_id"]))
    return e[["exception_id", "transaction_id", "raised_at", "exception_type", "severity", "dept_id",
              "resolved_at", "hours_to_resolve"]].reset_index(drop=True)


# --------------------------------------------------------------------------- #
# Stage 5-6: Load + export
# --------------------------------------------------------------------------- #
def load(ctx, tables: dict[str, pd.DataFrame]):
    WAREHOUSE.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(WAREHOUSE))
    con.execute((SQL / "01_schema.sql").read_text())
    order = ["dim_department", "dim_customer", "dim_employee", "fact_transactions",
             "fact_service_requests", "fact_expenses", "fact_exceptions"]
    for name in order:
        df = tables[name]
        con.register("df_src", df)
        cols = ", ".join(df.columns)
        con.execute(f"INSERT INTO {name} ({cols}) SELECT {cols} FROM df_src")
        con.unregister("df_src")
        ctx.rows_out[name] = len(df)
        log.info("  loaded %-24s %8d rows", name, len(df))
    con.execute((SQL / "02_kpi_views.sql").read_text())
    if ctx.issues:
        issues = pd.concat(ctx.issues, ignore_index=True)
        con.register("iss", issues)
        con.execute("INSERT INTO etl_dq_issues SELECT * FROM iss")
    return con


def export(ctx, con, tables):
    for d in (CLEAN, TABLEAU, REJECTED):
        d.mkdir(parents=True, exist_ok=True)
        for f in d.glob("*.csv"):
            f.unlink()
    for name, df in tables.items():
        df.to_csv(CLEAN / f"{name}.csv", index=False)
    for table, parts in ctx.rejected.items():
        pd.concat(parts).to_csv(REJECTED / f"rejected_{table}.csv", index=False)

    # Tableau extracts: denormalised facts + pre-aggregated KPI views
    extracts = {
        "tableau_transactions": """
            SELECT t.*, d.dept_name, d.function, d.processing_sla_minutes, c.segment AS customer_segment
            FROM fact_transactions t
            JOIN dim_department d ON d.dept_id = t.processing_dept_id
            LEFT JOIN dim_customer c USING (customer_id)""",
        "tableau_service_requests": """
            SELECT r.*, d.dept_name, c.segment AS customer_segment
            FROM fact_service_requests r JOIN dim_department d USING (dept_id)
            LEFT JOIN dim_customer c USING (customer_id)""",
        "tableau_expenses": """
            SELECT x.*, d.dept_name, d.function, d.region FROM fact_expenses x JOIN dim_department d USING (dept_id)""",
        "tableau_exceptions": """
            SELECT e.*, t.region, t.txn_type, d.dept_name FROM fact_exceptions e
            JOIN fact_transactions t USING (transaction_id) LEFT JOIN dim_department d ON d.dept_id = e.dept_id""",
        "kpi_monthly": "SELECT * FROM v_kpi_monthly",
        "kpi_dept_monthly": "SELECT * FROM v_kpi_dept_monthly",
        "kpi_region_monthly": "SELECT * FROM v_kpi_region_monthly",
        "kpi_service_dept_monthly": "SELECT * FROM v_service_dept_monthly",
        "kpi_cost_category_monthly": """
            SELECT month_start, category, ROUND(SUM(amount_gbp), 2) AS cost_gbp
            FROM fact_expenses GROUP BY ALL ORDER BY month_start, category""",
        "kpi_service_category_monthly": """
            SELECT month_start, category, COUNT(*) AS requests,
                   SUM(escalated::INT) AS escalated,
                   COUNT(*) FILTER (WHERE sla_met = FALSE) AS sla_breaches,
                   COUNT(*) FILTER (WHERE sla_met IS NOT NULL) AS resolved_valid,
                   ROUND(SUM(resolution_hours), 2) AS resolution_hours_sum,
                   COUNT(*) FILTER (WHERE csat_score >= 4) AS csat_satisfied,
                   COUNT(csat_score) AS csat_responses,
                   COUNT(*) FILTER (WHERE is_open) AS still_open
            FROM fact_service_requests GROUP BY ALL ORDER BY month_start, category""",
        "kpi_exceptions_monthly": """
            SELECT date_trunc('month', e.raised_at)::DATE AS month_start,
                   CASE WHEN t.region = 'North' THEN 'North' ELSE 'Other regions' END AS area,
                   e.exception_type, COUNT(*) AS exceptions
            FROM fact_exceptions e JOIN fact_transactions t USING (transaction_id)
            GROUP BY ALL ORDER BY month_start, area, exception_type""",
    }
    for name, q in extracts.items():
        con.execute(f"COPY ({q}) TO '{TABLEAU / (name + '.csv')}' (HEADER, DELIMITER ',')")
    log.info("  exported %d clean tables, %d Tableau extracts, %d rejected files",
             len(tables), len(extracts), len(ctx.rejected))


def archive_incoming(ctx):
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    moved = []
    for f in INCOMING.glob("*.csv"):
        shutil.move(str(f), ARCHIVE / f.name)
        moved.append(f.name)
    if moved:
        log.info("  archived incoming batch files: %s", ", ".join(moved))


def run(ctx: RunContext) -> duckdb.DuckDBPyConnection:
    def timed(stage, fn, *a):
        t0 = time.perf_counter()
        out = fn(*a)
        ctx.stage_seconds[stage] = round(time.perf_counter() - t0, 3)
        return out

    log.info("STAGE 1 extract")
    src = timed("1_extract", extract, ctx)

    log.info("STAGE 2-4 clean / validate / transform")
    def transform_all():
        depts = build_departments(src, ctx)
        emps = build_employees(src, ctx)
        custs = build_customers(src, ctx)
        txn = build_transactions(src, ctx, depts, emps, custs)
        sr = build_service_requests(src, ctx, depts, custs)
        exp = build_expenses(src, ctx, depts)
        exc = build_exceptions(src, ctx, txn)
        return {"dim_department": depts, "dim_customer": custs, "dim_employee": emps, "fact_transactions": txn,
                "fact_service_requests": sr, "fact_expenses": exp, "fact_exceptions": exc}
    tables = timed("2_clean_validate_transform", transform_all)

    log.info("STAGE 5 load warehouse + KPI views")
    con = timed("3_load", load, ctx, tables)
    log.info("STAGE 6 export")
    timed("4_export", export, ctx, con, tables)
    archive_incoming(ctx)
    return con
