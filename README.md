# Enterprise Business Operations Analytics & Automated Reporting System

**FinServe Solutions (fictional) · Banking / Financial Services · End-to-end BI and process automation · Software cost: £0**

**Author:** [Abdulrahman Balogun](https://abnbalo.github.io) · [Portfolio case study](https://abnbalo.github.io/projects/finserve-operations/) · [Tableau Public dashboards](https://public.tableau.com/app/profile/abdulrahman.balogun/viz/FinServeOperationsPerformanceSyntheticData/A-ExecutivePerformance)

> All data in this repository is **synthetic**, generated with a fixed random seed for a fictional company. No real customer, employee or business data is used, and no figure here describes a real organisation.

## The business problem

FinServe Solutions processes financial transactions and customer service requests across five regions. Management reported seven problems: manual reporting, growing processing delays, opaque operating costs, inconsistent reporting between departments, no timely view of performance, slow complaint resolution, and duplicate or missing data in reports.

This project delivers a system that gathers and cleans the data automatically, analyses it with SQL, publishes KPIs to dashboards, writes a weekly performance report with insights and recommendations, and documents everything for the people who will run it.

## What it found (synthetic data, Jan 2025 – Dec 2026)

| Finding | Evidence |
|---|---|
| The **North region** fails 4.3% of transactions, **2.4× the rest of the company** (1.8%) | `sql/results/q04_*` |
| North processing time rose **48% year on year** by Nov 2026 (6.0 → 8.9 min), and **60% of its exceptions since June 2026 are system timeouts** (26% before, 27% in other regions) — consistent with a platform problem, not staffing | `q07`, `q12` |
| **Customer Service – West** missed its 90% service SLA in **all of the last 12 months** (average 81.4%), the only team to do so | `q05`, `q13` |
| A missed SLA cuts satisfied-customer share from **91% to 39%**; missed *and* escalated, to **10%** | `q11` |
| Complaints and fraud reports escalate at **26% and 32%**, five to six times other categories | `q10` |
| Technology (+16%) and third-party (+18%) are the fastest-growing cost lines, but unit cost per transaction is falling because volume grew 23% | `q09` |
| The pipeline removes, rejects, corrects or flags **14,146 records** per run under 25 documented validation rules (21 triggered on this data); 348 are quarantined for review | `docs/06_data_quality_report.md` |

The full write-up for management is in [`docs/08_executive_summary.md`](docs/08_executive_summary.md).

## Dashboards

Three interactive dashboards (Executive performance, Operational efficiency, Customer service) are live on **[Tableau Public](https://public.tableau.com/app/profile/abdulrahman.balogun/viz/FinServeOperationsPerformanceSyntheticData/A-ExecutivePerformance)**, built from `data/tableau/finserve_kpis_tableau.csv`. A web version with KPI cards is in `dashboards/web/`, and `dashboards/tableau_build_guide.md` describes a fuller Tableau build.

## Architecture

```
 Sources                        Automated pipeline (run_pipeline.py)                    Outputs
 ───────────────────────        ───────────────────────────────────────────────         ─────────────────────────────
 SQLite "core system" ──┐       1 Extract   CSV + Excel + SQL, new weekly batch          data/warehouse/finserve.duckdb
 CRM export (CSV)      ─┤       2 Clean     dedupe, dates, categories, codes             data/tableau/*.csv  (Tableau)
 Payments export (CSV) ─┼──▶    3 Validate  25 rules: reject / correct / flag     ──▶    reports/weekly/*.md|.html
 Weekly batch (CSV)    ─┤       4 Transform SLA flags, resolution time, keys             data/rejected/*.csv (quarantine)
 Case mgmt (CSV)       ─┤       5 Load      DuckDB star schema + KPI views               logs/ (run log, JSONL, benchmarks)
 Finance (Excel)       ─┤       6 Export    Tableau extracts, DQ summary                 sql/results/ (analysis, assertions)
 Exceptions (CSV)      ─┘       7 Report    weekly KPIs, misses, insights, actions
                                Scheduled weekly: Windows Task Scheduler or cron
```

## Repository map

| Path | What it is |
|---|---|
| `scripts/generate_data.py` | Builds the seven synthetic source tables with deliberate data-quality faults |
| `run_pipeline.py` | Single entry point for the scheduled job (exit code 1 on failure) |
| `pipeline/etl.py` | Extract → clean → validate → transform → load → export |
| `pipeline/report.py` | Automated Weekly Operations Performance Report |
| `sql/01_schema.sql` | Star schema (3 dimensions, 4 facts, 2 audit tables) |
| `sql/02_kpi_views.sql` | Single definition of every KPI |
| `sql/03_analysis_queries.sql` | 13 business questions: joins, CTEs, window functions, subqueries, gaps-and-islands |
| `sql/04_data_quality_checks.sql` | 10 post-load assertions (all PASS) |
| `scripts/run_sql_analysis.py` | Runs the analysis and assertions, writes `sql/results/` |
| `dashboards/web/` | Source of the three interactive dashboards (published version linked below) |
| `dashboards/tableau_build_guide.md` | How to rebuild the same three dashboards in Tableau Public |
| `knime/knime_build_guide.md` | Node-by-node KNIME version of the pipeline |
| `scheduling/` | Windows Task Scheduler XML + batch file, cron line |
| `docs/` | BRD, stakeholder matrix, technical spec, data dictionary, ETL doc, SOP, data quality report, executive summary, change request, benchmark, case study |
| `reports/weekly/` | Generated weekly report (Markdown + HTML) |

## Run it

```bash
pip install -r requirements.txt
python scripts/generate_data.py      # create synthetic sources (once)
python run_pipeline.py               # ETL + warehouse + Tableau extracts + weekly report (~3 s)
python scripts/run_sql_analysis.py   # SQL analysis + data-quality assertions
```

The source data and row-level outputs aren't stored in the repository, because they're large and fully reproducible: the first two commands rebuild them exactly. Requires Python 3.10+. DuckDB is embedded, so there is no database server to install. To use PostgreSQL instead, see *Portability* in `docs/03_technical_specification.md`.

## Tools: what was used and what each stands for

| Contract skill | This project | Note |
|---|---|---|
| Alteryx workflow development | Python/pandas pipeline, with a KNIME build guide for the same workflow | KNIME and Python show transferable visual-workflow and ETL skills. **They are not hands-on Alteryx experience.** |
| Tableau | Three dashboards published on Tableau Public | |
| SQL | DuckDB (PostgreSQL-compatible syntax) | |
| Scheduling | Windows Task Scheduler / cron calling `run_pipeline.py` | |

## Honest limits

- Data is synthetic. Findings show the method working on planted patterns, not insight into a real business.
- Automated run times in `logs/benchmarks.csv` are measured. The manual baseline in `docs/10_automation_benchmark.md` is a protocol for **you** to time; no manual figure is claimed.
- The transactions table represents transactions that need operational handling (about 4–5k a month), not every card swipe, which is why unit costs are in pounds rather than pence.
