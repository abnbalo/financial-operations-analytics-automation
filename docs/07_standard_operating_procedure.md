# Standard Operating Procedure (SOP): Weekly Operations Reporting

| | |
|---|---|
| **Procedure** | SOP-BI-001 Weekly operations data refresh and performance report |
| **Owner** | BI Analyst (primary), BI Lead (backup) |
| **Frequency** | Every Monday, 07:00 (scheduled); manual re-run when needed |
| **Time required** | Unattended run about 3 seconds; analyst review 15–20 minutes |

## 1. Purpose

Refresh the operations warehouse, dashboards and weekly performance report from the latest source extracts, and check that the outputs can be trusted before they go to management.

## 2. Prerequisites (one-off setup)

1. Install Python 3.10 or later.
2. Clone the repository and run `pip install -r requirements.txt`.
3. Register the scheduled job (section 6).
4. Confirm you can write to `data/`, `logs/` and `reports/`.

## 3. Weekly procedure

| Step | Action | Expected result | If not |
|---|---|---|---|
| 1 | By Monday 06:30, confirm the new payments batch `transactions_<from>_to_<to>.csv` is in `data/raw/incoming/`, and the other exports in `data/raw/` have been replaced with this week's versions | One new batch file; source files dated today | Chase the source owner (section 7); the job can run late |
| 2 | At 07:00 the scheduler runs `run_pipeline.py` | — | Run it manually: `python run_pipeline.py` |
| 3 | Open the newest `logs/pipeline_<run_id>.log` | Last line reads `finished: SUCCESS` | Go to section 5 |
| 4 | Check the extract lines: transaction rows should be roughly last week's plus one week of volume (about 1,100–1,300 more) | Volume in the expected range | A big drop usually means a truncated file. Stop and investigate before distributing |
| 5 | Check data-quality counts in the log against last week (`data/clean/dq_summary_latest.csv`) | Similar order of magnitude per rule | A rule jumping more than 3× needs a look at `data/rejected/` before release |
| 6 | Run `python scripts/run_sql_analysis.py` | `PASS` for all 10 assertions | Do not release; go to section 5 |
| 7 | Open `reports/weekly/weekly_report_<week>.html` | Period is last Monday–Sunday; KPIs filled | Re-run step 2 |
| 8 | Read sections 3–5 (departments missing targets, insights, recommendations). Add context you know of, such as a system outage, in an email covering note | — | — |
| 9 | Refresh dashboards: re-upload the `data/tableau/kpi_*.csv` files (web dashboard) or refresh the extract in Tableau Public | Latest complete month shown | See the Tableau build guide |
| 10 | Send the report to the distribution list by 09:00 | — | — |
| 11 | Commit `logs/` and `reports/` to Git with the message `Weekly run <week>` | Audit trail kept | — |

## 4. Reviewing rejected records

Weekly, send `data/rejected/rejected_<table>.csv` to the owning team:

| File | Owner | Typical cause |
|---|---|---|
| `rejected_transactions.csv` | Payments Operations | Wrong type on a reversal; bad date in the export |
| `rejected_expenses.csv` | Finance Business Partner | Cost centre not coded |
| `rejected_exceptions.csv` | Exception queue manager | Exception raised on a transaction that was itself rejected |

Corrected records come back in the next week's source extract. **Never edit files in `data/clean/` or the warehouse by hand.** Fix the source and re-run.

## 5. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `FileNotFoundError` in the log | A source export is missing or renamed | Restore it in `data/raw/` with the expected name; re-run |
| `ConstraintException` on load (primary or foreign key) | A new fault the rules don't catch, such as a new department code | Find the record in the error message, add or extend a rule (ETL doc, "Adding a rule"), re-run |
| Report shows last week's period | The new batch wasn't in `incoming/` | Add the file and re-run; the run is idempotent |
| An assertion fails | Rule regression or a source change | Do not release. Query the failing check in DuckDB to see the rows |
| Dashboard numbers differ from the report | The dashboard extract wasn't refreshed | Repeat step 9 |

To query the warehouse directly: `python -c "import duckdb; print(duckdb.connect('data/warehouse/finserve.duckdb').sql('SELECT * FROM v_kpi_monthly'))"`

## 6. Scheduling

- **Windows:** edit the paths in `scheduling/run_weekly.bat`, then in Task Scheduler choose *Import Task…* → `scheduling/FinServe_Weekly_Report_Task.xml`. The task runs Mondays at 07:00 and records the exit code in its history (0 = success).
- **macOS/Linux:** add the line in `scheduling/crontab.txt` with `crontab -e`.
- Test it by right-clicking the task and choosing **Run**, then check that a new log file appeared.

## 7. Contacts

| Area | Contact |
|---|---|
| Payments platform extracts | Payments Operations team lead |
| Case-management extracts | Customer Service systems owner |
| Finance workbook | Finance Business Partner |
| Pipeline code | BI Lead |

## 8. Change control

Changes to rules, KPI definitions or targets need a change request (template: `09_change_request_CR001.md`), approval from the KPI owner, a test run and an update to this SOP and the data dictionary.
