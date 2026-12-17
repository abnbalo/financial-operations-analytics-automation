# Data Dictionary

## 1. Source files (`data/raw/`)

| Source | Format | System it represents | Refresh |
|---|---|---|---|
| `source_system.db` → `departments`, `employees` | SQLite | Core HR / organisation system | On change |
| `customers.csv` | CSV | CRM export | Weekly |
| `transactions_history.csv` | CSV | Payments platform history | One-off |
| `incoming/transactions_<from>_to_<to>.csv` | CSV | Payments platform weekly batch | Weekly, moved to `archive/` once processed |
| `service_requests.csv` | CSV | Case-management export | Weekly |
| `operational_expenses.xlsx` (sheet `Expenses`) | Excel | Finance workbook | Monthly |
| `processing_exceptions.csv` | CSV | Exception queue export | Weekly |

## 2. Warehouse tables

### dim_department
| Column | Type | Description |
|---|---|---|
| dept_id | VARCHAR PK | `D01`–`D20` |
| dept_name | VARCHAR | e.g. *Payments Operations - North* |
| function | VARCHAR | Payments Operations, Customer Service, Card Operations, Lending Operations, Fraud & Disputes, Compliance, Finance, Technology, Support Function |
| region | VARCHAR | North, South, East, West, Central |
| planned_headcount | INTEGER | Budgeted heads |
| processing_sla_minutes | INTEGER | Processing time target; NULL for non-processing departments |
| monthly_budget_gbp | DECIMAL | Monthly operating cost budget |
| sla_target_pct | DECIMAL | Attainment target for SLA, % (90) |

### dim_customer
| Column | Type | Description |
|---|---|---|
| customer_id | VARCHAR PK | `C000001`… |
| segment | VARCHAR | Retail, Premier, SME, Corporate |
| region | VARCHAR | Home region |
| join_date | DATE | Relationship start |
| risk_rating | VARCHAR | Low, Medium, High |
| is_active | BOOLEAN | Active relationship |

### dim_employee
| Column | Type | Description |
|---|---|---|
| employee_id | VARCHAR PK | `E0001`… |
| full_name | VARCHAR | Fictional name |
| dept_id | VARCHAR FK | Department |
| role | VARCHAR | Team Leader, Senior Analyst, Analyst |
| hire_date | DATE | |
| fte | DECIMAL | Full-time equivalent (0.6–1.0) |

### fact_transactions
| Column | Type | Description |
|---|---|---|
| transaction_id | VARCHAR PK | `T0000001`… |
| customer_id | VARCHAR | NULL allowed (rule TXN-03) |
| txn_timestamp | TIMESTAMP | When the transaction was submitted |
| txn_date, week_start, month_start | DATE | Derived calendar keys; week starts Monday |
| txn_type | VARCHAR | Card Purchase, Faster Payment, Direct Debit, Transfer, Loan Repayment, International Payment, Refund |
| channel | VARCHAR | Mobile, Online, Branch, Phone |
| amount_gbp | DECIMAL | Negative only for refunds (BR-07) |
| status | VARCHAR | Completed, Failed, Reversed, Pending |
| processing_minutes | DECIMAL | Minutes from submission to processing; NULL while pending |
| processed_timestamp | TIMESTAMP | |
| processing_dept_id | VARCHAR FK | Department that processed it |
| employee_id | VARCHAR | Processor |
| region | VARCHAR | Processing department's region; for Central departments, the customer's region; `Unknown` if neither |
| is_failed | BOOLEAN | status = Failed |
| within_sla | BOOLEAN | processing_minutes ≤ department target; NULL while pending |
| dq_flags | VARCHAR | Non-blocking rule IDs, `;`-separated |

### fact_service_requests
| Column | Type | Description |
|---|---|---|
| request_id | VARCHAR PK | `SR000001`… |
| customer_id | VARCHAR | NULL allowed (SR-03) |
| opened_at, resolved_at | TIMESTAMP | resolved_at NULL while open |
| opened_date, week_start, month_start | DATE | Calendar keys on opened date |
| category | VARCHAR | Account Query, Card Issue, Payment Issue, Complaint, Fraud Report, Loan Enquiry |
| priority | VARCHAR | Critical, High, Medium, Low |
| channel | VARCHAR | Phone, Chat, Email, Branch |
| dept_id | VARCHAR FK | Customer service team |
| region | VARCHAR | Team's region |
| assigned_employee_id | VARCHAR | Handler |
| status | VARCHAR | Resolved, Open, In Progress |
| is_open | BOOLEAN | Not yet resolved |
| escalated | BOOLEAN | Escalated to a senior handler or complaints team |
| sla_hours | INTEGER | Critical 4, High 24, Medium 48, Low 72 |
| resolution_hours | DECIMAL | resolved_at − opened_at; NULL if open or invalid (SR-04) |
| sla_met | BOOLEAN | resolution_hours ≤ sla_hours; NULL if open or invalid |
| csat_score | INTEGER | 1–5 survey score; NULL if no response |
| dq_flags | VARCHAR | Non-blocking rule IDs |

### fact_expenses
| Column | Type | Description |
|---|---|---|
| expense_id | VARCHAR PK | `X00001`… |
| dept_id | VARCHAR FK | Cost-owning department |
| expense_date, month_start | DATE | |
| category | VARCHAR | Staff Costs, Technology, Premises, Third-Party Services, Training, Travel |
| amount_gbp | DECIMAL | |
| supplier_type | VARCHAR | Internal, Contracted, Ad hoc |
| approved_by | VARCHAR | Approver role |

### fact_exceptions
| Column | Type | Description |
|---|---|---|
| exception_id | VARCHAR PK | `EX00001`… |
| transaction_id | VARCHAR FK | Transaction that raised it |
| raised_at, resolved_at | TIMESTAMP | |
| exception_type | VARCHAR | System Timeout, Validation Error, Insufficient Funds, Fraud Hold, Duplicate Submission, Manual Review |
| severity | VARCHAR | High, Medium, Low |
| dept_id | VARCHAR FK | Owning department |
| hours_to_resolve | DECIMAL | |

## 3. KPI definitions

| KPI | Formula | Grain available | Direction |
|---|---|---|---|
| Transactions | COUNT(transactions) | month, week, region, dept | — |
| Success rate | Completed ÷ (all − Pending) | month, week | higher better |
| Failure (error) rate | Failed ÷ (all − Pending) | month, region, dept | lower better |
| Average processing time | AVG(processing_minutes), pending excluded | month, region, dept | lower better |
| Processing SLA compliance | share of finalised transactions with `within_sla` | month, region, dept | higher better |
| Outstanding transactions | COUNT(status = Pending) | now | lower better |
| Value processed | SUM(amount_gbp) of Completed | month, region | — |
| Operating cost | SUM(expenses) | month, dept, category | lower better |
| Cost per completed transaction | operating cost ÷ completed transactions | month | lower better |
| Cost per transaction (dept) | dept cost ÷ dept transactions | dept × month | lower better |
| Transactions per FTE | dept transactions ÷ dept FTE | dept × month | higher better |
| Service requests | COUNT(requests) by opened date | month, team, category | — |
| Service SLA compliance | share of valid resolved requests with `sla_met` | month, team | higher better |
| SLA breaches | COUNT(sla_met = FALSE) | month, team | lower better |
| Average resolution time | AVG(resolution_hours) | month, team | lower better |
| Customer satisfaction | share of CSAT responses scoring 4 or 5 | month, team | higher better |
| Escalation rate | share of requests escalated | month, team, category | lower better |
| Complaint escalation rate | escalated complaints ÷ complaints | month | lower better |
| Month-on-month growth | transactions ÷ previous month − 1 | month | — |
| Complete month flag | month end ≤ latest transaction date | month | used to hide the partial current month from trends |

## 4. Tableau extracts (`data/tableau/`)

| File | Grain | Purpose |
|---|---|---|
| `tableau_transactions.csv` | transaction | Row-level fact with department, function, SLA target, customer segment |
| `tableau_service_requests.csv` | request | Row-level fact with team and segment |
| `tableau_expenses.csv` | expense line | With department, function, region |
| `tableau_exceptions.csv` | exception | With region, transaction type, department |
| `kpi_monthly.csv`, `kpi_dept_monthly.csv`, `kpi_region_monthly.csv`, `kpi_service_dept_monthly.csv` | as views | Pre-aggregated KPIs, fastest option for Tableau Public |
| `kpi_cost_category_monthly.csv`, `kpi_service_category_monthly.csv`, `kpi_exceptions_monthly.csv` | month × category | Cost, request-category and exception mixes |
