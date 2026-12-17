# ETL Workflow Documentation

The pipeline is `run_pipeline.py` → `pipeline/etl.py` → `pipeline/report.py`. Each step below corresponds to a function, and to a node group in the KNIME version (`knime/knime_build_guide.md`).

## Flow

```
[Extract]──▶[Clean]──▶[Validate]──▶[Transform]──▶[Load DuckDB]──▶[KPI views]──▶[Export]──▶[Weekly report]──▶[Archive batch]
    │                      │                                                        │
    └─ file manifest       └─ etl_dq_issues + data/rejected/                        └─ data/tableau/, data/clean/
       (name, rows, SHA)                                                               logs/ (run log, JSONL, benchmarks)
```

## Step 1 — Extract

| Source | Reader | Notes |
|---|---|---|
| `source_system.db` | `sqlite3` + `pd.read_sql` | `SELECT * FROM departments`, `employees` |
| `customers.csv`, `service_requests.csv`, `processing_exceptions.csv` | `pd.read_csv(dtype=str)` | Read everything as text so nothing is coerced before validation |
| `transactions_history.csv` + `archive/*.csv` + `incoming/*.csv` | `pd.read_csv` per file, concatenated | Adds `_source_file` lineage column |
| `operational_expenses.xlsx` | `pd.read_excel(sheet_name="Expenses")` | Column names renamed to snake_case |

A manifest of each file's name, row count and SHA-256 prefix is written to the run record, so any output can be traced to the exact inputs.

## Step 2 — Clean (standardise)

| Operation | Implementation | Example |
|---|---|---|
| Trim, case-fold and map categories | `_std(series, MAP)` | `COMPLETE`, `success`, `Completed ` → `Completed`; `mobile app` → `Mobile`; `Sth` → `South` |
| Parse mixed date formats | `_parse_dt` tries ISO `yyyy-mm-dd HH:MM:SS`, ISO date, UK `dd/mm/yyyy HH:MM`, UK date | `07/12/2026 14:05` → 2026-12-07 14:05 |
| Normalise codes | upper-case, strip `-` and spaces | `d03`, `D-03`, ` D03` → `D03` |
| Numeric conversion | `pd.to_numeric(errors="coerce")` | Unparseable → NaN, then caught by a rule |

## Step 3 — Validate

Each rule records the affected IDs with an action: **removed** (duplicate), **rejected** (quarantined to `data/rejected/`), **corrected** (value fixed) or **flagged** (kept, marked in `dq_flags`). Rule order matters: duplicates first, so a duplicate is not counted again under another rule.

| Rule | Table | Check | Action | Business rule |
|---|---|---|---|---|
| CUS-01 | customers | Exact duplicate row | removed | |
| CUS-02 | customers | Duplicate customer_id | removed (keep first) | |
| CUS-03 | customers | Inconsistent region/segment spelling | corrected | |
| TXN-01 | transactions | Exact duplicate row (re-sent file) | removed | BR-01 |
| TXN-02 | transactions | Same ID, different content | removed (keep latest export) | BR-01 |
| TXN-09 | transactions | Non-standard status or channel | corrected | |
| TXN-05 | transactions | Unparseable or impossible date (e.g. 30 Feb) | rejected | BR-02 |
| TXN-06 | transactions | Dated after the data cut-off | rejected | BR-02 |
| TXN-08 | transactions | Missing amount | rejected | BR-03 |
| TXN-04 | transactions | Negative amount on a non-refund | rejected | BR-07 |
| TXN-10 | transactions | Positive amount on a refund | flagged | BR-07 |
| TXN-07 | transactions | Missing or invalid department | corrected from employee's department | BR-05 |
| TXN-07b | transactions | Department could not be imputed | rejected | BR-05 |
| TXN-03 | transactions | Missing or unknown customer_id | flagged, kept | BR-04 |
| SR-01 | service requests | Exact duplicate | removed | |
| SR-02 | service requests | Inconsistent category | corrected | |
| SR-05 | service requests | Invalid opened date | rejected | |
| SR-03 | service requests | Missing customer_id | flagged | BR-04 |
| SR-04 | service requests | Resolved before opened | flagged, excluded from SLA | BR-08 |
| EXP-01 | expenses | Exact duplicate | removed | |
| EXP-02 | expenses | Department code format | corrected | |
| EXP-03 | expenses | Missing department | rejected | BR-09 |
| EXP-04 | expenses | Missing amount | rejected | |
| EXC-01 | exceptions | Exact duplicate | removed | |
| EXC-02 | exceptions | No matching transaction (orphan) | rejected | BR-10 |

## Step 4 — Transform

| Derived field | Logic |
|---|---|
| `week_start` | date − weekday (Monday) |
| `month_start` | first day of month |
| `region` (transactions) | department region; Central departments use the customer's region |
| `is_failed` | status = Failed |
| `within_sla` | processing_minutes ≤ department `processing_sla_minutes`; NULL when Pending |
| `sla_hours` | priority → 4/24/48/72 |
| `resolution_hours` | (resolved − opened) in hours; NULL if open or SR-04 |
| `sla_met` | resolution_hours ≤ sla_hours |
| `hours_to_resolve` (exceptions) | resolved − raised |

## Step 5 — Load

`sql/01_schema.sql` drops and recreates the tables with primary keys, foreign keys and NOT NULL constraints, then frames are inserted in dependency order (dimensions, then facts). `sql/02_kpi_views.sql` builds the KPI views. Audit tables are created only if missing, so history accumulates.

## Step 6 — Export

- `data/clean/*.csv`: each warehouse table
- `data/tableau/*.csv`: 4 denormalised facts and 7 KPI aggregates
- `data/rejected/rejected_<table>.csv`: quarantined rows with `rejected_rule`
- `data/clean/dq_summary_latest.csv`: rule counts for this run

## Step 7 — Report

See `pipeline/report.py`. It finds the latest complete week, compares it with the previous week and the 13-week average, lists departments missing targets over four weeks, and writes rule-based insights and recommendations.

## Step 8 — Archive

Files in `incoming/` move to `archive/` only after a successful run, so a failed run leaves the batch in place for the next attempt.

## Adding a rule

1. Add the check in the relevant `build_*` function using `ctx.issue(...)`, and `ctx.reject(...)` if the rows should be quarantined.
2. Give it the next rule ID and add it to the table above and to `06_data_quality_report.md`.
3. If it guards a business rule, add a matching assertion to `sql/04_data_quality_checks.sql`.
4. Run the pipeline and `scripts/run_sql_analysis.py`, and commit the updated logs.
