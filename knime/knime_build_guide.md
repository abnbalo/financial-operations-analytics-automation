# KNIME Build Guide: the FinServe ETL workflow

This guide rebuilds `pipeline/etl.py` as a visual workflow in **KNIME Analytics Platform** (free, open source), showing the kind of drag-and-drop workflow development the contract asks for under Alteryx. Node names are from KNIME 5.x; menu locations can change between versions, so search the Node Repository by name.

> KNIME experience shows transferable visual-workflow skills. It is **not** the same as hands-on Alteryx experience, so describe it accurately in bids. An Alteryx equivalent for each node is given so you can talk through the mapping.

## 0. Setup

1. Install KNIME Analytics Platform from knime.com.
2. File → New → *New KNIME Workflow*, named `FinServe_Weekly_ETL`.
3. Install the **KNIME DuckDB** or **KNIME Database** extension if it is not already present (File → Install KNIME Extensions).
4. Create a workflow variable `project_dir` pointing to the repository folder. Use it in every file path so the workflow is portable.

## 1. Workflow layout

Build the workflow as **components** (select nodes → right-click → *Create Component*), one per stage, so the top level reads like the pipeline diagram:

```
[Extract] → [Clean & Validate: Transactions] → [Transform] → [Load DuckDB] → [Export] → [Run log]
          → [Clean & Validate: Service]      ↗
          → [Clean & Validate: Expenses]     ↗
          → [Clean & Validate: Exceptions]   ↗
```

## 2. Extract component

| Node | Settings | Alteryx equivalent |
|---|---|---|
| SQLite Connector | `data/raw/source_system.db` | Input Data (ODBC/SQLite) |
| DB Table Selector ×2 → DB Reader ×2 | `departments`, `employees` | Input Data |
| CSV Reader | `customers.csv`; *Advanced → read all columns as String* | Input Data |
| List Files/Folders | `data/raw`, filter `transactions_*.csv`, include subfolders `incoming`, `archive` | Directory |
| CSV Reader (path from table) | Reads each file listed; adds a *path* column for lineage | Dynamic Input |
| Concatenate | Union of all transaction files | Union |
| Excel Reader | `operational_expenses.xlsx`, sheet `Expenses` | Input Data |
| CSV Reader ×2 | `service_requests.csv`, `processing_exceptions.csv` | Input Data |

## 3. Clean & Validate: Transactions

Each validation rule writes its failures to a side branch. All side branches are concatenated into one **DQ issues** table with columns `record_id, rule_id, rule_name, action`.

| Step | Node(s) | Settings | Rule |
|---|---|---|---|
| 1 | Duplicate Row Filter | All columns except `path`; *remove duplicates*. Second output (duplicates) → Constant Value Column `rule_id = TXN-01` → DQ branch | TXN-01 |
| 2 | Duplicate Row Filter | Column `transaction_id`; *keep last row* | TXN-02 |
| 3 | String Manipulation | `status_clean = strip(lowerCase($status$))`; same for channel | — |
| 4 | Cell Replacer | Dictionary table from `knime/mappings/status_map.csv`: `complete→Completed`, `success→Completed`, `declined→Failed`, `in progress→Pending` …; same for channel | TXN-09 |
| 5 | String to Date&Time ×2 | Branch with Rule-based Row Splitter on `regexMatcher($txn_timestamp$, "^\\d{4}-.*")`: ISO format `yyyy-MM-dd HH:mm:ss`; UK format `dd/MM/yyyy HH:mm`; *Fail on error: off* → missing = invalid | — |
| 6 | Concatenate | Re-join the ISO and UK branches | — |
| 7 | Row Splitter | `txn_timestamp` missing → reject branch | TXN-05 |
| 8 | Row Splitter (Date&Time-based Row Filter) | `txn_timestamp > 2026-12-13 23:59:59` → reject | TXN-06 |
| 9 | Row Splitter | `amount_gbp` missing → reject | TXN-08 |
| 10 | Rule-based Row Splitter | `$amount_gbp$ < 0 AND $txn_type$ != "Refund" => TRUE` → reject | TXN-04 (BR-07) |
| 11 | String Manipulation | `processing_dept_id = upperCase(strip($processing_dept_id$))` | — |
| 12 | Joiner (left outer) with employees on `employee_id` | Brings `emp_dept_id` | — |
| 13 | Column Expressions | `if (column("processing_dept_id") == null \|\| !["D01",…,"D20"].includes(...)) column("emp_dept_id") else column("processing_dept_id")`; flag `TXN-07` when replaced | TXN-07 |
| 14 | Rule Engine | `MISSING $customer_id$ => "TXN-03"` into `dq_flags` | TXN-03 |
| 15 | Table Writer (or CSV Writer) | Reject branch → `data/rejected/rejected_transactions.csv` | — |

Alteryx mapping: Unique (steps 1–2), Formula (3, 11, 13), Find Replace (4), DateTime Parse (5), Filter (7–10), Join (12), Multi-Field Formula (14), Output Data (15).

## 4. Clean & Validate: other tables

| Table | Nodes and rules |
|---|---|
| Service requests | Duplicate Row Filter (SR-01) → Cell Replacer on category (SR-02) → String to Date&Time ×2 → Rule Engine: `$resolved_at$ < $opened_at$ => "SR-04"`, `MISSING $customer_id$ => "SR-03"` |
| Expenses | Column Renamer (snake_case) → Duplicate Row Filter (EXP-01) → String Manipulation `upperCase(replace(strip($dept_id$),"-",""))` (EXP-02) → Row Splitter: missing dept or not in department list (EXP-03), missing amount (EXP-04) |
| Exceptions | Duplicate Row Filter (EXC-01) → Reference Row Splitter against clean `transaction_id` (EXC-02 orphans) |
| Customers | Duplicate Row Filter (CUS-01/02) → Cell Replacer for region/segment (CUS-03) |

## 5. Transform component

| Field | Node | Expression |
|---|---|---|
| `week_start` | Date&Time Shift + Extract Date&Time Fields | Shift by −(day of week − 1) days |
| `month_start` | Modify Date | Set day of month = 1 |
| `region` | Joiner to departments, then Column Expressions | Central → customer's region |
| `within_sla` | Joiner to departments + Rule Engine | `$status$ = "Pending" => MISSING`, `$processing_minutes$ <= $processing_sla_minutes$ => TRUE`, `TRUE => FALSE` |
| `resolution_hours` | Date&Time Difference | Granularity hours; set missing when SR-04 |
| `sla_met` | Rule Engine | `$resolution_hours$ <= $sla_hours$` |

## 6. Load component

1. **DuckDB Connector** (or a generic DB Connector with the DuckDB JDBC driver) → file `data/warehouse/finserve.duckdb`.
2. **DB SQL Executor** running `sql/01_schema.sql` (paste the script, or read it with a File Reader into a flow variable).
3. **DB Writer** per table, in the order dim_department → dim_customer → dim_employee → fact tables. Set *Append*, because the schema script already created empty tables with constraints.
4. **DB SQL Executor** running `sql/02_kpi_views.sql`.

Alteryx: Output Data (In-DB) or Write Data In-DB, plus Dynamic Input for SQL.

## 7. Export and logging component

| Output | Nodes |
|---|---|
| Tableau extracts | DB Query Reader (`SELECT * FROM v_kpi_monthly` etc.) → CSV Writer to `data/tableau/` |
| DQ issues | GroupBy on `rule_id, rule_name, action` (count) → CSV Writer `data/clean/dq_summary_latest.csv`; DB Writer to `etl_dq_issues` |
| Run log | Timer Info node (stage timings) + Create Date&Time Range (now) → Table Creator → DB Writer to `etl_run_log` |
| Archive | List Files/Folders on `incoming` → Transfer Files (move) to `archive`, connected after the DB Writer with a flow variable connection so it runs only after the load |

## 8. Running it on a schedule

KNIME Analytics Platform (desktop) does not include a server scheduler. Two free options:

1. **Batch mode from the command line**, called by Windows Task Scheduler or cron:
   ```
   knime.exe -nosplash -reset -nosave -application org.knime.product.KNIME_BATCH_APPLICATION ^
     -workflowDir="C:\Projects\financial-operations-analytics-automation\knime\FinServe_Weekly_ETL"
   ```
   Test this on your own machine. Batch-mode flags differ between KNIME versions; check `knime -application org.knime.product.KNIME_BATCH_APPLICATION -help`.
2. Keep the **Python pipeline** as the scheduled job and use the KNIME workflow as the visual, documented equivalent.

Paid KNIME Business Hub offers managed scheduling. It isn't needed for this project.

## 9. What to put in the portfolio

- `knime/FinServe_Weekly_ETL.knwf` (File → Export KNIME Workflow, with *reset workflow* ticked so no data is exported)
- Screenshots of the top level and of each component, saved in `knime/screenshots/`
- A short note comparing KNIME's output counts with the Python pipeline's: they should match `docs/06_data_quality_report.md` exactly, which is a useful reconciliation test in itself
