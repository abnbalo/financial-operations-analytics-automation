# Automation Benchmark

The contract asks for "data tools and projects that deliver measurable business value". This page separates what has been **measured** from what you still need to **measure yourself**, so that nothing you claim in a bid is invented.

## 1. Measured: automated run time

Recorded automatically in `logs/benchmarks.csv` on every run (synthetic data: about 134,000 source rows, 7 tables, 3 file formats).

| Stage | Seconds (typical run) |
|---|---:|
| Extract (CSV, Excel, SQLite) | 0.6 |
| Clean, validate, transform (25 validation rules) | 0.9 |
| Load DuckDB + KPI views | 0.5 |
| Export clean, Tableau and rejected files | 0.7 |
| Weekly report | < 0.1 |
| **Total** | **about 2.8** |

Measured in a cloud Linux container with 2 CPU cores. Your laptop will give different figures; rerun and use your own numbers.

## 2. To measure: the manual baseline

There is no real "before" process for a fictional company, so the manual time must come from you doing the work by hand once. **Don't quote the illustrative figures from the project brief as results.**

### Protocol

Use the same week of data the pipeline processes (`incoming/transactions_2026-12-07_to_2026-12-13.csv` plus the other sources). Time each task with a stopwatch, in a spreadsheet, without code:

| # | Manual task | Done when | Your time (min) |
|---|---|---|---:|
| M1 | Open the 6 source files and combine the transaction files | One sheet of all transactions | |
| M2 | Remove duplicates, fix status and channel spellings, convert UK dates | Clean sheet | |
| M3 | Find and set aside invalid rows (negative non-refunds, future dates, missing amounts) | Rejected list | |
| M4 | Fill in missing departments from the employee list (lookup) | No blanks | |
| M5 | Calculate the 11 weekly KPIs and the previous-week comparison | KPI table | |
| M6 | Calculate failure rate and SLA by region and by department; find who misses target | Exceptions table | |
| M7 | Write the report text and format it | Report ready to send | |
| | **Total manual** | | |

### Recording the result

| Metric | Manual (measured by you) | Automated (measured) | Reduction |
|---|---:|---:|---:|
| Data preparation (M1–M4) | ___ min | 1.5 s | ___% |
| Reporting (M5–M7) | ___ min | 1.3 s plus 15–20 min analyst review | ___% |
| **Weekly total** | ___ min | ~20 min including review | ___% |

Reduction = (manual − automated) ÷ manual. Example arithmetic only: if the manual total were 240 minutes and the automated total 20 minutes including review, the reduction would be 220 ÷ 240 = 91.7%.

Count the analyst's review time (SOP steps 3–8) in the automated total. Claiming "3 seconds against 4 hours" would overstate the saving.

## 3. Value that doesn't depend on a stopwatch

These are measured from the pipeline output and are safe to quote **for the simulated environment**:

- 816 re-sent duplicate payment records removed each run, which would otherwise overstate volume by about 0.8%.
- 348 invalid records quarantined with a reason, instead of flowing into totals.
- 100% of KPIs come from one definition (`sql/02_kpi_views.sql`), so departments can no longer report different numbers for the same measure.
- 10 of 10 post-load assertions pass, and totals reconcile to the fact tables.

## 4. How to phrase it in a bid

> "In a simulated banking-operations environment I automated a weekly reporting process covering 134k records from CSV, Excel and SQL sources. The pipeline runs in under 3 seconds, applies 25 documented validation rules and reduced my measured manual preparation time from X to Y minutes."

Use your own X and Y. Say "simulated" and name the tools you actually used.
