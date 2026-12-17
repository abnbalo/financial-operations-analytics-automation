# Data Quality Report

Source: pipeline run of the synthetic dataset (counts in `data/clean/dq_summary_latest.csv`, record-level detail in table `etl_dq_issues`). The source data was generated with known faults, so the report also shows that each fault was caught.

## 1. Summary

| Table | Rows extracted | Rows loaded | Removed (duplicates) | Rejected (quarantined) | Corrected | Flagged (kept) |
|---|---:|---:|---:|---:|---:|---:|
| Customers | 10,120 | 10,000 | 120 | 0 | 622 | 0 |
| Transactions | 100,830 | 99,721 | 830 | 279 | 11,010 | 499 |
| Service requests | 15,090 | 15,000 | 90 | 0 | 311 | 68 |
| Operational expenses | 5,040 | 4,960 | 40 | 40 | 183 | 0 |
| Processing exceptions | 3,025 | 2,971 | 25 | 29 | 0 | 0 |
| **Total** | **134,105** | **132,652** | **1,105** | **348** | **12,126** | **567** |

Departments (20) and employees (200) came from the source database and passed all checks. Of the 134,105 extracted fact and customer rows, 98.9% were loaded and 0.26% quarantined.

## 2. Results by rule

| Rule | Description | Action | Records |
|---|---|---:|---:|
| CUS-01 | Exact duplicate customer row | removed | 120 |
| CUS-03 | Inconsistent region/segment spelling | corrected | 622 |
| TXN-01 | Exact duplicate row | removed | 816 |
| TXN-02 | Duplicate transaction_id (kept latest) | removed | 14 |
| TXN-09 | Inconsistent status/channel category | corrected | 10,611 |
| TXN-05 | Invalid transaction date | rejected | 45 |
| TXN-06 | Future-dated transaction | rejected | 35 |
| TXN-08 | Missing amount | rejected | 60 |
| TXN-04 | Negative amount on non-refund | rejected | 139 |
| TXN-07 | Missing/invalid department (imputed from employee) | corrected | 399 |
| TXN-03 | Missing customer_id | flagged | 499 |
| SR-01 | Exact duplicate row | removed | 90 |
| SR-02 | Inconsistent category spelling | corrected | 311 |
| SR-03 | Missing customer_id | flagged | 40 |
| SR-04 | Resolved before opened (excluded from SLA) | flagged | 28 |
| EXP-01 | Exact duplicate row | removed | 40 |
| EXP-02 | Department code format | corrected | 183 |
| EXP-03 | Missing department (cannot allocate cost) | rejected | 25 |
| EXP-04 | Missing amount | rejected | 15 |
| EXC-01 | Exact duplicate row | removed | 25 |
| EXC-02 | Orphan exception (no matching transaction) | rejected | 29 |

Rules with no hits in this run (CUS-02, TXN-07b, TXN-10, SR-05) stay active and guard against faults not present in this dataset.

## 3. Points for the data owners

1. **Re-sent payment files** (816 exact duplicates, about 0.8% of rows). Without de-duplication, volumes and value would be overstated. Ask the payments platform team to add an idempotent export or a batch ID.
2. **Inconsistent category values** are the most common fault (10,611 status and channel values, about 10.5% of transactions). Fixing the platform's export to use controlled values would remove the need for mapping.
3. **139 negative non-refund amounts** were quarantined rather than made positive. Some may be reversals booked under the wrong type, so Payments Operations should review `data/rejected/rejected_transactions.csv`.
4. **499 transactions with no customer ID** are kept for operational KPIs but cannot support customer analysis. The CRM link should be mandatory at capture.
5. **28 service requests resolved before they were opened** suggest back-dating or clock errors in case management. They are excluded from SLA figures so they don't flatter compliance.
6. **20 orphan exceptions** point at transaction IDs that don't exist (another 9 point at transactions rejected above).
7. **25 expense lines with no department**, worth £61,044 in total, cannot be allocated, so departmental costs are understated by that amount until Finance assigns them (`rejected_expenses.csv`).

## 4. Post-load assertions

All ten checks in `sql/04_data_quality_checks.sql` return zero failing rows: no duplicate IDs, no invalid negative amounts, no out-of-range dates, no orphan keys, only standard category values, no negative resolution times, and KPI totals that reconcile to the fact tables. See `sql/results/dq_assertions.md`.
