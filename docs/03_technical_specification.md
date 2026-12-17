# Technical Specification

## 1. Solution overview

A batch analytics pipeline written in Python, loading an embedded DuckDB warehouse. KPIs are defined once in SQL views and consumed by the weekly report, the dashboards and the Tableau extracts. A single entry point (`run_pipeline.py`) is scheduled weekly.

| Layer | Technology | Why |
|---|---|---|
| Sources | SQLite, CSV, Excel (.xlsx) | Mirrors a typical mixed estate: a database, system exports and a finance workbook |
| Processing | Python 3.10+, pandas | Free, scriptable and schedulable. The same steps are specified for KNIME in `knime/knime_build_guide.md` |
| Warehouse | DuckDB (single file `data/warehouse/finserve.duckdb`) | Columnar analytical SQL with no server. Syntax is close to PostgreSQL |
| KPI layer | SQL views (`sql/02_kpi_views.sql`) | One governed definition per KPI |
| Visualisation | Web dashboards from the same KPI extracts; Tableau Public (build guide) | Interactive and shareable |
| Reporting | `pipeline/report.py` → Markdown + HTML | Readable in email, Git or a browser |
| Scheduling | Windows Task Scheduler / cron | Available on any machine at no cost |
| Version control | Git / GitHub | Portfolio and change history |

## 2. Data model

Star schema. Grain and keys:

| Table | Grain | Key | Rows (latest run) |
|---|---|---|---:|
| `dim_department` | department | `dept_id` | 20 |
| `dim_customer` | customer | `customer_id` | 10,000 |
| `dim_employee` | employee | `employee_id` | 200 |
| `fact_transactions` | transaction | `transaction_id` | 99,721 |
| `fact_service_requests` | service request | `request_id` | 15,000 |
| `fact_expenses` | expense line | `expense_id` | 4,960 |
| `fact_exceptions` | processing exception | `exception_id` | 2,971 |
| `etl_run_log` | pipeline run | `run_id` | appended each run |
| `etl_dq_issues` | record × rule × run | — | appended each run |

```
dim_customer ─┐                ┌── dim_department ──┐
              ├─ fact_transactions ─── fact_exceptions │
dim_employee ─┘        │                               ├── fact_expenses
                       └── (customer) fact_service_requests ┘
```

Derived columns added in the pipeline: `txn_date`, `week_start` (ISO Monday), `month_start`, `region`, `is_failed`, `within_sla`, `resolution_hours`, `sla_met`, `dq_flags`.

## 3. KPI views

| View | Grain | Used by |
|---|---|---|
| `v_kpi_monthly` | month | Executive cards and trends, CSAT, cost per transaction, MoM growth, `is_complete_month` |
| `v_kpi_dept_monthly` | processing department × month | Department table, heatmap, cost vs productivity |
| `v_kpi_region_monthly` | region × month | Regional ranking, processing time and error rate by region (CR-001) |
| `v_service_dept_monthly` | service team × month | Service SLA by team, CSAT, escalation (CR-001) |

## 4. Pipeline design

| Stage | Function | Input → output | Failure behaviour |
|---|---|---|---|
| 1 Extract | `extract()` | sources → DataFrames; file manifest with SHA-256 | Missing file or sheet raises; run marked FAILED |
| 2–4 Clean, validate, transform | `build_*()` | raw → clean frames; issues and rejects | Each rule logs the count; rejects saved |
| 5 Load | `load()` | frames → DuckDB tables, then views | Schema constraints (PK, FK, NOT NULL) enforced on insert |
| 6 Export | `export()` | warehouse → `data/clean`, `data/tableau`, `data/rejected` | Overwrites previous extracts |
| 7 Report | `report.build()` | warehouse → `reports/weekly/` | Skippable with `--no-report` |
| Archive | `archive_incoming()` | `incoming/*.csv` → `archive/` | Only after a successful load |

Design choices:
- **Full refresh, idempotent.** Every run rebuilds the warehouse from all sources (history, archive and incoming). Re-running gives the same result, and a bad run can be fixed by correcting the source and running again. At this volume a full rebuild takes about 3 seconds. Above roughly 10 million rows, switch to an incremental load keyed on `week_start`.
- **Nothing disappears silently.** Every removed, rejected, corrected or flagged record is written to `etl_dq_issues` with its rule ID and run ID; rejected rows are kept in `data/rejected/`.
- **Database constraints as a second line of defence.** Primary and foreign keys in `01_schema.sql` stop bad rows the rules missed.
- **Independent assertions.** `sql/04_data_quality_checks.sql` tests the loaded result, separately from the pipeline's own rules.

## 5. Monitoring and logging

| Artefact | Content |
|---|---|
| `logs/pipeline_<run_id>.log` | Readable log: stages, rule counts, rows loaded |
| `logs/pipeline_runs.jsonl` | One JSON object per run: status, stage timings, rows in and out, rejects, file hashes |
| `logs/benchmarks.csv` | Stage timings per run, for the automation benchmark |
| `etl_run_log` (table) | Same run summary, queryable |
| Exit code | 0 success, 1 failure, so the scheduler can alert |

## 6. Security and privacy

- Synthetic data only. In a real deployment, pseudonymous IDs stay in the warehouse and dashboards show aggregates only.
- No credentials are stored in code. A real source connection would read them from environment variables or the OS credential store.
- Tableau Public publishes openly, so only synthetic or aggregated public-safe extracts may be published there.

## 7. Portability to PostgreSQL

The SQL uses DuckDB features that differ slightly from PostgreSQL:

| DuckDB | PostgreSQL equivalent |
|---|---|
| `COUNT(*) FILTER (WHERE …)` | identical |
| `GROUP BY ALL` | list the columns |
| `QUALIFY` | wrap in a subquery and filter on the window column |
| `strftime(date, '%b')` | `to_char(date, 'Mon')` |
| `MEDIAN(x)` | `percentile_cont(0.5) WITHIN GROUP (ORDER BY x)` |
| `INTERVAL 1 MONTH` | `INTERVAL '1 month'` |

To load PostgreSQL, replace `duckdb.connect` in `etl.load` with a SQLAlchemy engine and write each frame with `DataFrame.to_sql`.

## 8. Testing

| Test | How | Result |
|---|---|---|
| End-to-end run from a clean state | delete outputs, run generator and pipeline | SUCCESS |
| Warehouse assertions | `scripts/run_sql_analysis.py` | 10 of 10 PASS |
| Reconciliation | KPI view total = fact row count (dq10) | PASS |
| Rule coverage | every injected fault type caught by a named rule | see data quality report |
| Reproducibility | two runs from the same seed give identical KPI extracts | identical |
| Change request CR-001 | region and team SLA views and charts render | see `09_change_request_CR001.md` |
