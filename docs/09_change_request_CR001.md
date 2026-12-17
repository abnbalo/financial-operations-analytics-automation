# Change Request CR-001: SLA compliance by region and department

| | |
|---|---|
| **Raised by** | Head of Customer Experience |
| **Date raised** | Week 4 of the build |
| **Priority** | Should have |
| **Status** | Implemented, tested and closed |

## 1. Request

| | |
|---|---|
| **Original requirement (BRD v1.0)** | Report monthly SLA compliance for the company. |
| **New requirement** | Let managers analyse SLA compliance by region **and** by department, for both transaction processing and service requests, over time. |
| **Reason** | A company figure of 91–95% hid the fact that one service team was well below target. Managers need to see where a breach comes from to act on it. |

## 2. Impact assessment

| Area | Impact | Effort |
|---|---|---|
| Data | None. `region`, `dept_id`, `within_sla` and `sla_met` were already in the fact tables | — |
| SQL | Two new views: `v_kpi_region_monthly`, `v_service_dept_monthly`. `v_kpi_dept_monthly` gains `processing_sla_rate` | Low |
| Pipeline | Export the new views as Tableau extracts | Low |
| Dashboards | Executive: regional ranking. Operational: processing time and error rate by region, department heatmap. Customer service: SLA by team over time, regional comparison | Medium |
| Weekly report | "Departments missing targets" section now checks each department over four weeks | Low |
| Documentation | BRD (FR-11), data dictionary, technical spec, SOP | Low |
| Risk | Small teams have few requests per week, so weekly team rates are noisy | Mitigated: use four-week and monthly windows, not single weeks |

Decision: **approved** by the sponsor. No effect on timeline, since the work fitted into week 5.

## 3. Changes made

1. **Specification.** Technical spec section 3 lists the two new views; BRD v1.1 adds FR-11.
2. **SQL.** `sql/02_kpi_views.sql`: added `v_kpi_region_monthly` and `v_service_dept_monthly` (with `sla_target_rate` so charts can draw the target line).
3. **Analysis.** `q05_departments_consistently_missing_sla` and `q13_consecutive_months_missing_target` answer "who consistently misses SLA?".
4. **Dashboards.** Heatmap of processing SLA (department × month); SLA-by-team line chart with a 90% target line; regional ranking bars.
5. **Report.** `report.py` assesses each processing and service department against its target over the trailing four weeks.

## 4. Testing

| Test | Expected | Result |
|---|---|---|
| Sum of `transactions` in `v_kpi_region_monthly` = row count of `fact_transactions` | Equal | Pass (99,721) |
| Sum of `requests` in `v_service_dept_monthly` = row count of `fact_service_requests` | Equal | Pass (15,000) |
| Request-weighted average of team SLA against company service SLA, month by month | Within 0.5 points (team rates are weighted by all requests, the company rate by resolved ones) | Pass (largest gap 0.26 points) |
| Heatmap shows 8 processing departments × 12 months | 96 cells | Pass |
| Known planted pattern (West team below target) appears | West highlighted in every month | Pass: 12 of 12 months below 90% |

## 5. Outcome

The change surfaced the most important customer-service finding in the project: Customer Service – West missed SLA every month, which the company average had hidden.
