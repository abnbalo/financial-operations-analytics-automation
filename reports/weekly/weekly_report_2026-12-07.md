# Weekly Operations Performance Report
**FinServe Solutions** · Reporting period: **7 December 2026 – 13 December 2026** · Generated automatically (run `20261217_224800`)

> Synthetic data for a fictional company. Figures are produced by the project pipeline, not by a real business.

## 1. Headline KPIs

| KPI | This week | Previous week | 13-week avg | Change vs prev. |
|---|---:|---:|---:|---|
| Transactions processed | 1,243 | 1,124 | 1,166 | ▲ +10.6% |
| Transaction success rate | 97.0% | 97.1% | 96.9% | ▼ -0.1% ⚠️ |
| Failed transactions | 31 | 30 | 31 | ▲ +3.3% ⚠️ |
| Outstanding (pending) transactions | 41 | 0 | 0 |  |
| Average processing time (min) | 5.8 | 6.0 | 5.8 | ▼ -3.7% ✅ |
| Processing SLA compliance | 95.8% | 94.4% | 95.4% | ▲ +1.5% ✅ |
| Service requests opened | 155 | 155 | 168 | ▬ +0.0% |
| Service SLA compliance (resolved) | 92.3% | 90.8% | 92.1% | ▲ +1.6% ✅ |
| Average resolution time (hrs) | 21.1 | 25.0 | 23.8 | ▼ -15.3% ✅ |
| Customer satisfaction (CSAT 4-5) | 88.0% | 80.5% | 84.1% | ▲ +9.3% ✅ |
| Escalated requests | 10 | 12 | 16 | ▼ -16.7% ✅ |

*Service SLA and resolution time cover requests already resolved; requests opened late in the week may still be open.*

## 2. Regional performance (this week)

| Region | Transactions | Failed | Failure rate | Avg processing (min) | Processing SLA |
|---|---:|---:|---:|---:|---:|
| North | 297 | 15 | 5.2% | 8.5 | 90.7% |
| South | 271 | 7 | 2.7% | 4.9 | 98.5% |
| East | 233 | 6 | 2.7% | 5.1 | 96.4% |
| West | 247 | 2 | 0.8% | 4.7 | 97.9% |
| Central | 193 | 1 | 0.5% | 5.0 | 96.7% |

## 3. Departments missing performance targets (trailing 4 weeks)

| Department | Target missed |
|---|---|
| Payments Operations - North | processing SLA 89.4% (target ≥95%); failure rate 4.8% (target ≤2.5%) |
| Lending Operations | processing SLA 92.1% (target ≥95%) |
| Card Operations | failure rate 2.6% (target ≤2.5%) |
| Customer Service - West | service SLA 76.9% (target ≥90%); CSAT 79.3% (target ≥80%) |
| Customer Service - Central | CSAT 73.2% (target ≥80%) |
| Customer Service - North | CSAT 79.8% (target ≥80%) |

## 4. Insights

- Transaction failure rate is highest in the **North** region (5.2% vs 1.7% across other regions), and its average processing time is 8.5 min.
- The most common processing exception over the last four weeks was **System Timeout** (77 of 165).
- **Customer Service - West** has the lowest service SLA compliance over four weeks (76.9%), with an escalation rate of 8.1%.

## 5. Recommendations

1. Prioritise a root-cause review of processing failures in the North region; introduce automated exception alerts when its daily failure rate exceeds 2.5%.
2. Escalate system-timeout exceptions to IT Operations with a capacity and integration review.
3. Review staffing and case routing in Customer Service - West; consider an SLA-breach early-warning queue at 75% of the SLA window.

## 6. Data quality and processing log (this run)

14,146 records were removed, rejected, corrected or flagged by validation rules. Rejected records are held in `data/rejected/` for review.

| Rule | Description | Action | Records |
|---|---|---|---:|
| CUS-01 | Exact duplicate customer row | removed | 120 |
| CUS-03 | Inconsistent region/segment spelling | corrected | 622 |
| EXC-01 | Exact duplicate row | removed | 25 |
| EXC-02 | Orphan exception (no matching transaction) | rejected | 29 |
| EXP-01 | Exact duplicate row | removed | 40 |
| EXP-02 | Department code format | corrected | 183 |
| EXP-03 | Missing department (cannot allocate cost) | rejected | 25 |
| EXP-04 | Missing amount | rejected | 15 |
| SR-01 | Exact duplicate row | removed | 90 |
| SR-02 | Inconsistent category spelling | corrected | 311 |
| SR-03 | Missing customer_id | flagged | 40 |
| SR-04 | Resolved before opened (excluded from SLA) | flagged | 28 |
| TXN-01 | Exact duplicate row | removed | 816 |
| TXN-02 | Duplicate transaction_id (kept latest) | removed | 14 |
| TXN-03 | Missing customer_id | flagged | 499 |
| TXN-04 | Negative amount on non-refund | rejected | 139 |
| TXN-05 | Invalid transaction date | rejected | 45 |
| TXN-06 | Future-dated transaction | rejected | 35 |
| TXN-07 | Missing/invalid department (imputed from employee) | corrected | 399 |
| TXN-08 | Missing amount | rejected | 60 |
| TXN-09 | Inconsistent status/channel category | corrected | 10,611 |
