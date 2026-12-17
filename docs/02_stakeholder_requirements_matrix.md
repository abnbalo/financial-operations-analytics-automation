# Stakeholder Requirements Matrix

Influence and interest: H = high, M = medium, L = low.

| Stakeholder | Influence / interest | What they need | Questions they ask | Delivered through | Frequency | Acceptance criterion |
|---|---|---|---|---|---|---|
| Chief Operating Officer (sponsor) | H / H | One consolidated view of performance and cost; early warning | "Are we on target? Where are the problems?" | Dashboard A (Executive), weekly report sections 1–5, executive summary | Weekly, monthly | Sees all headline KPIs and the departments missing targets on one page |
| Head of Operations | H / H | Processing time, failures, bottlenecks by region and department | "Which teams and regions are slipping, and why?" | Dashboard B (Operational), SQL q04, q07, q12 | Weekly | Can trace a regional failure spike to department and exception type |
| Operations team leaders | M / H | Their own department against target | "Did my team hit SLA last week?" | Heatmap, department table, weekly report section 3 | Weekly | Department-level SLA and failure rate visible for the last 12 months |
| Head of Customer Experience | H / H | Complaint volume, resolution time, SLA, CSAT, escalations; **SLA by region and team (CR-001)** | "Which team breaches SLA and what does it cost us in satisfaction?" | Dashboard C (Customer service), q10, q11 | Weekly | SLA compliance by team and month, with target line |
| Finance Business Partner | M / M | Cost by department and category, against budget; unit cost | "Who is over budget? What does a transaction cost?" | Dashboard A cost chart, q01, q08, q09 | Monthly | Cost variance to budget per department; cost per transaction trend |
| Head of Risk & Compliance | M / M | Data quality, auditability, exception trends | "Can we trust and evidence these numbers?" | Data quality report, `etl_dq_issues`, rejected-record files, run logs | Monthly | Every excluded record traceable to a rule ID and run ID |
| IT Operations | M / L | Stable scheduled job, clear failure signal, no new infrastructure | "What runs, when, and how do we know it failed?" | SOP, scheduler files, exit codes, `pipeline_runs.jsonl` | On change | Job runs unattended and returns a non-zero exit code on failure |
| BI analysts (future maintainers) | L / H | Understand and extend the solution | "Where is each KPI defined? How do I add a rule?" | Technical spec, data dictionary, ETL doc, SOP | On change | New analyst can run and change the pipeline using the docs alone |

## Conflicts and how they were resolved

| Conflict | Resolution |
|---|---|
| Operations wanted failures measured against all transactions; Finance wanted pending ones excluded | BR-06: pending excluded from rates until finalised; pending shown separately as "outstanding" |
| Customer Experience wanted transactions with no customer ID deleted; Operations needed them for volume | BR-04: kept and flagged; excluded only from customer-level analysis |
| Refunds appear as negative amounts, which a naive "no negatives" rule would delete | BR-07: negatives valid for refunds only, others quarantined for review |
| Monthly SLA reporting was too coarse for Customer Experience | Change request CR-001 approved and delivered |
