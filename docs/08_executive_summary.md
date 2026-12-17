# Executive Summary: Operations Performance Review

**To:** Chief Operating Officer · **From:** BI & Data Automation Consultant · **Data to:** 13 December 2026

> Based on synthetic data for the fictional FinServe Solutions. The figures show what the system reports; they describe no real business.

## Headline

Company performance is broadly on target: **96.8% of transactions succeed** and **95.1% are processed within SLA** (November 2026). The averages hide two problems that need action. **The North region's processing is getting worse**, and **Customer Service – West has missed its SLA every month for almost two years.**

## Key findings

**1. North region: failures and delays rising since June 2026.**
North fails **4.3%** of transactions over the whole period, **2.4 times** the rest of the company (1.8%). In the last three complete months the gap widened to **5.6% against 1.7%**. Its average processing time rose from 6.0 minutes in November 2025 to **8.9 minutes in November 2026 (+48%)**, while every other region stayed flat. Since June, **60% of North's processing exceptions are system timeouts**, compared with 26% before June and 27% in the other regions. This points to the platform or integration the North team relies on, not to the people.

**2. Customer Service – West misses its SLA consistently.**
West resolved **81.4%** of requests within SLA over the last 12 months against a 90% target. It missed the target in **every one of the last 23 months**, the only team to do so. The other four teams average 93–95%.

**3. SLA breaches drive dissatisfaction.**
When a request is resolved within SLA, **91%** of customers rate the service 4 or 5. When the SLA is missed, that falls to **39%**, and to **10%** if the case is also escalated. Complaints (26%) and fraud reports (32%) escalate five to six times as often as other requests.

**4. Costs are rising more slowly than volume.**
Transaction volume grew **23%** year on year (June–November) while total operating cost grew **9%**, so unit cost is falling. Within cost, **third-party services (+18%)** and **technology (+16%)** are growing fastest and should be watched.

**5. Data quality is now measured, not assumed.**
Each weekly run catches about 14,000 data issues, mostly inconsistent category values, plus 816 re-sent duplicate payment records that would otherwise overstate volume. 348 records are quarantined for review and every exclusion is traceable to a rule.

## Recommendations

| # | Action | Owner | Expected effect |
|---|---|---|---|
| 1 | Root-cause review of system timeouts in North payment processing; IT capacity and integration review | Head of Operations + IT Operations | Return North failure rate below the 2.5% target |
| 2 | Automated alert when a region's daily failure rate exceeds 2.5%, built on the existing pipeline | BI | Problems found in days, not months |
| 3 | Staffing and routing review for Customer Service – West; early-warning queue at 75% of the SLA window | Head of Customer Experience | West SLA to 90% |
| 4 | Complaint and fraud cases routed straight to senior handlers to cut escalations | Head of Customer Experience | Lower escalation, higher CSAT |
| 5 | Ask source owners to fix export quality: controlled status values, batch IDs, mandatory customer link | Data owners | Fewer corrections, more reliable customer analysis |

## What changed in reporting

The weekly pack is now produced by one scheduled job. It ingests the new data, validates it, recalculates every KPI from one definition, and writes this report and the dashboards. It also lists any department missing its targets. See `10_automation_benchmark.md` for measured run times.
