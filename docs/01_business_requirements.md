# Business Requirements Document (BRD)

| | |
|---|---|
| **Project** | Enterprise Business Operations Analytics & Automated Reporting System |
| **Organisation** | FinServe Solutions (fictional) |
| **Sponsor** | Chief Operating Officer |
| **Author** | BI & Data Automation Consultant |
| **Version** | 1.1 (includes CR-001, see `09_change_request_CR001.md`) |
| **Status** | Approved for build |

## 1. Background

FinServe processes payments, card transactions, loan repayments and refunds for retail, premier, SME and corporate customers in five regions (North, South, East, West, Central). Twenty departments handle the work, five of which are customer service teams. Reporting is assembled by hand each week from exports of the payments platform, the case-management system, the CRM, a finance workbook and the core system.

## 2. Problem statement

| # | Problem reported by management | Business impact |
|---|---|---|
| P1 | Performance reports are prepared manually | Analyst time spent copying data, not analysing it; reports arrive late |
| P2 | Transaction processing delays are increasing | SLA breaches, customer detriment, regulatory exposure |
| P3 | Operational costs are hard to monitor | Overspend found late; no unit-cost view |
| P4 | Departments use inconsistent reporting methods | Conflicting numbers in the same meeting |
| P5 | No timely visibility of performance | Problems found weeks after they start |
| P6 | Complaints take too long to resolve | Lower satisfaction, more escalations, complaint-handling risk |
| P7 | Report data contains duplicates and missing values | Wrong totals, lost confidence in the numbers |

## 3. Objectives

| ID | Objective | Measure of success |
|---|---|---|
| O1 | Automate data gathering, cleaning and report production | Weekly pack produced by one scheduled job with no manual steps |
| O2 | One governed definition of each KPI | All dashboards and reports read the same KPI views |
| O3 | Visibility of operations, cost and service performance | Three dashboards for three audiences, refreshed by the pipeline |
| O4 | Detect and explain underperformance | Report lists departments missing targets, with insights and recommended actions |
| O5 | Trustworthy data | Every rejected or altered record traceable to a documented rule |
| O6 | Operable by others | SOP, data dictionary and technical spec good enough for a new analyst to run and maintain it |

## 4. Scope

**In scope:** transactions, service requests, operational expenses, processing exceptions, customers, departments, employees; weekly batch processing; three dashboards; weekly report; documentation.

**Out of scope:** real-time streaming; customer-level personal data beyond IDs and segment; changes to source systems; financial accounting (expenses are management information, not the ledger).

## 5. Functional requirements

| ID | Requirement | Priority | Delivered by |
|---|---|---|---|
| FR-01 | Ingest CSV, Excel and SQL database sources | Must | `etl.extract` |
| FR-02 | Pick up new weekly transaction files dropped in `data/raw/incoming/` and archive them after a successful run | Must | `etl.extract`, `etl.archive_incoming` |
| FR-03 | Remove duplicates, standardise dates and categories, handle missing values | Must | Rules in section 7 |
| FR-04 | Flag or quarantine invalid records with the reason | Must | `etl_dq_issues` table, `data/rejected/` |
| FR-05 | Calculate success rate, processing time, department performance, SLA compliance, complaint resolution | Must | `sql/02_kpi_views.sql` |
| FR-06 | Load a queryable analytics database | Must | DuckDB star schema |
| FR-07 | Produce Tableau-ready extracts | Must | `data/tableau/` |
| FR-08 | Weekly performance report with KPIs, comparisons, misses, insights and recommendations | Must | `pipeline/report.py` |
| FR-09 | Record each run's timings, row counts and status | Must | `logs/` and `etl_run_log` |
| FR-10 | Run unattended on a schedule and signal failure | Should | `scheduling/`, exit codes |
| FR-11 | Analyse SLA compliance by region **and** department (CR-001) | Should | `v_kpi_region_monthly`, `v_service_dept_monthly`, heatmap |

## 6. KPI targets (agreed with stakeholders)

| KPI | Target | Applies to |
|---|---|---|
| Transaction success rate | ≥ 97.0% company | Organisation |
| Failure (error) rate | ≤ 2.5% | Each processing department |
| Processing SLA compliance | ≥ 95% within department time target | Each processing department |
| Department processing time targets | Payments 15 min · Card Ops 12 · Fraud & Disputes 15 · Lending 20 | |
| Service SLA compliance | ≥ 90% of resolved requests within priority SLA | Each customer service team |
| Priority SLAs | Critical 4 h · High 24 h · Medium 48 h · Low 72 h | Service requests |
| Customer satisfaction | ≥ 80% of CSAT responses scoring 4–5 | Organisation and teams |

## 7. Business rules

| ID | Rule |
|---|---|
| BR-01 | A transaction ID appears once. If the same ID is exported twice with different content, the latest export wins. |
| BR-02 | Transactions dated in the future, or with an impossible date, are rejected. |
| BR-03 | A transaction with no amount is rejected. |
| BR-04 | Transactions with no customer ID are **kept** for operational volume and processing KPIs, flagged, and excluded from customer analysis. |
| BR-05 | A missing or malformed department code is corrected from the processing employee's department; if that fails, the record is rejected. |
| BR-06 | Pending transactions are excluded from success, failure and SLA rates until finalised. |
| BR-07 | **Negative amounts are valid only for refunds.** A negative amount on any other type is rejected for review, not silently made positive. |
| BR-08 | A service request resolved before it was opened keeps its volume but is excluded from resolution-time and SLA figures. |
| BR-09 | An expense with no department cannot be allocated and is rejected; finance reviews it. |
| BR-10 | A processing exception must point at a valid transaction. |

## 8. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-01 | Full weekly run completes in under 5 minutes on a standard laptop (measured: about 3 seconds) |
| NFR-02 | Software cost £0: open-source or free tools only |
| NFR-03 | Reproducible: same inputs give the same outputs |
| NFR-04 | Published dashboards use synthetic or public data only |
| NFR-05 | No personal data beyond pseudonymous IDs leaves the warehouse |

## 9. Assumptions and constraints

- Source exports keep their current column names. A schema change fails the run loudly instead of loading bad data.
- Expense data arrives monthly, so weekly reports show cost at month level.
- KNIME and Tableau Public are used in place of Alteryx and Tableau Server; Tableau Public dashboards are publicly visible.

## 10. Sign-off

| Role | Name | Decision |
|---|---|---|
| COO (sponsor) | *[name]* | Approved |
| Head of Operations | *[name]* | Approved |
| Head of Customer Experience | *[name]* | Approved with CR-001 |
| Finance Business Partner | *[name]* | Approved |
