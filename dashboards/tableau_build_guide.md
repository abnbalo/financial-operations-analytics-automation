# Tableau Public Build Guide

Rebuild the three dashboards in **Tableau Public** (free) from the pipeline's extracts in `data/tableau/`. The published web version of the same dashboards (source in `dashboards/web/`) is the reference for layout and numbers. Your Tableau figures should match it exactly.

> Tableau Public workbooks are **public**. Publish only these synthetic extracts. A Tableau Public data source does not refresh on a schedule from a local file: re-open the workbook, refresh and re-publish after each pipeline run.

## 1. Data sources

| Data source | Files | Use |
|---|---|---|
| **KPI Monthly** | `kpi_monthly.csv` | Executive cards and trends |
| **Dept Monthly** | `kpi_dept_monthly.csv` | Department table, heatmap, scatter |
| **Region Monthly** | `kpi_region_monthly.csv` | Regional ranking and trends |
| **Service Team Monthly** | `kpi_service_dept_monthly.csv` | SLA by team |
| **Service Category Monthly** | `kpi_service_category_monthly.csv` | Categories, open complaints |
| **Cost Category Monthly** | `kpi_cost_category_monthly.csv` | Cost growth |
| **Exceptions Monthly** | `kpi_exceptions_monthly.csv` | Bottleneck analysis |
| *(optional)* **Transactions** | `tableau_transactions.csv` (about 21 MB) | Row-level drill-down; about 100k rows, well within Tableau Public's limits |

Set `month_start` to type **Date** in each source. Rates are stored as fractions (0.968), so format them as **Percentage**.

## 2. Calculated fields (KPI Monthly)

```text
// Is Complete Month (filter out the partial current month)
[Is Complete Month] = "true"          // or TRUE if Tableau reads it as Boolean

// Latest Complete Month
{ FIXED : MAX(IF [Is Complete Month] THEN [Month Start] END) }

// Is Latest / Is Previous
[Month Start] = [Latest Complete Month]
[Month Start] = DATEADD('month', -1, [Latest Complete Month])

// Current value / previous value for a card (repeat per KPI)
SUM(IF [Is Latest] THEN [Transactions] END)
SUM(IF [Is Previous] THEN [Transactions] END)

// % change (counts, money)
(SUM(IF [Is Latest] THEN [Transactions] END) / SUM(IF [Is Previous] THEN [Transactions] END)) - 1

// Point change (rates)
SUM(IF [Is Latest] THEN [Success Rate] END) - SUM(IF [Is Previous] THEN [Success Rate] END)

// Change colour: good or bad depends on the KPI's direction
IF [Success Rate Δ] >= 0 THEN "Good" ELSE "Bad" END      // higher is better
IF [Cost Δ] <= 0 THEN "Good" ELSE "Bad" END              // lower is better
```

Dept Monthly (weighted, so a 6-month figure isn't an average of averages):

```text
Finalised            = [Transactions] - [Pending]
Failure Rate (wtd)   = SUM([Failed]) / SUM([Finalised])
Processing SLA (wtd) = SUM([Processing Sla Rate] * [Finalised]) / SUM([Finalised])
Cost per Txn (wtd)   = SUM([Cost Gbp]) / SUM([Transactions])
Below SLA Target     = [Processing SLA (wtd)] < 0.95
Last 6 Months        = [Month Start] > DATEADD('month', -6, {FIXED : MAX([Month Start])}) AND [Month Start] <= DATE("2026-11-01")
```

Parameters: **Failure Target** = 0.025, **Processing SLA Target** = 0.95, **Service SLA Target** = 0.90. Use them for reference lines so targets live in one place.

## 3. Dashboard A — Executive Business Performance (1200 × 900)

| Sheet | Build |
|---|---|
| 7 KPI cards | One sheet each: Text mark with current value (large) and the change field (small, coloured by Good/Bad) |
| Monthly transactions | Columns `MONTH(Month Start)`, Rows `SUM(Transactions)`, Bar; filter Is Complete Month = True |
| Rates trend | Measure Values: Success Rate, Processing SLA Rate, Service SLA Rate, CSAT Rate; Line; axis fixed at 75%–100% |
| Regional ranking | Region Monthly, last 3 complete months; Rows Region, Columns Failure Rate (wtd), sorted descending; reference line = Failure Target; colour by above/below target |
| Cost growth | Cost Category Monthly; calculated growth Jun–Nov 2026 against Jun–Nov 2025 per category; horizontal bars; reference line = volume growth |
| Department table | Dept Monthly, last 6 months; text table with the weighted fields; red text where they miss target |

Actions: **Filter action** from the regional ranking to the department table (*Use as filter* on Region).

## 4. Dashboard B — Operational Efficiency

| Sheet | Build |
|---|---|
| 6 KPI cards | Avg processing time, Failed transactions, Error rate, Cost per transaction, Outstanding (sum of Pending), Txns per FTE |
| Processing time by region | Region Monthly, Line, Colour = Region, highlight action on legend |
| Error rate by region | Same, Failure Rate, reference line at Failure Target |
| **Department heatmap** | Dept Monthly, last 12 months: Columns `MONTH(Month Start)`, Rows Dept Name, Mark = Square, Colour = Processing SLA Rate, diverging palette centred at 0.95 (red below, green above), Label = value |
| Cost vs productivity | Scatter: Columns `AVG(Txns Per Fte)`, Rows Cost per Txn (wtd), Detail Dept Name, Label Dept Name, colour Below SLA Target |
| Bottleneck analysis | Exceptions Monthly where Month Start ≥ 2026-06-01; Rows Exception Type, Columns `SUM(Exceptions)` as **percent of total** computed per Area; side-by-side bars by Area |

## 5. Dashboard C — Customer Service Performance

| Sheet | Build |
|---|---|
| 6 KPI cards | Requests, Avg resolution hours, SLA breaches, Open complaints (Service Category Monthly: `SUM(IF [Category]="Complaint" THEN [Still Open] END)`), CSAT, Complaint escalation rate |
| Complaint trend | KPI Monthly, bars of Complaints |
| SLA by team | Service Team Monthly, Line by Dept Name, reference line = Service SLA Target |
| Resolution time | KPI Monthly, line of Avg Resolution Hours |
| Regional comparison | Service Team Monthly, last 6 months, weighted SLA bars with target line |
| Category table | Service Category Monthly, last 12 months: `SUM(Escalated)/SUM(Requests)`, `SUM(Sla Breaches)/SUM(Resolved Valid)`, `SUM(Resolution Hours Sum)/SUM(Resolved Valid)`, `SUM(Csat Satisfied)/SUM(Csat Responses)` |

## 6. Design checklist

- One headline sentence at the top of each dashboard stating what the numbers say now
- Every card states its period ("Nov 2026 vs Oct 2026")
- Colours: one neutral series colour; red only for "misses target"
- Tooltips on every chart with the exact value and the context (for example "312 failed of 5,209")
- A *Definitions* text box or tooltip that copies the KPI table from `docs/04_data_dictionary.md`
- Add a navigation button on each dashboard to the other two (Dashboard → Objects → Navigation)
- Mobile layout: Dashboard → Device Preview → Phone, cards stacked

## 7. Publish

File → Save to Tableau Public. Title: *FinServe Operations Performance (synthetic data)*. In the description, link to the GitHub repository and state that the data is synthetic.
