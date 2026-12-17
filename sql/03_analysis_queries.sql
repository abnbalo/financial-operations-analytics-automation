-- =============================================================================
-- 03_analysis_queries.sql  |  Business questions answered in SQL (DuckDB)
-- Run all with:  python scripts/run_sql_analysis.py   (results -> sql/results/)
-- Each query starts with "-- name:" so the runner can label its output.
-- Techniques shown: joins, CTEs, window functions (LAG, RANK, NTILE, moving
-- averages, running totals), conditional aggregation, subqueries, date maths.
-- =============================================================================

-- name: q01_highest_cost_departments
-- Q1. Which departments have the highest operational costs, and how far are they over budget?
WITH months AS (
    SELECT COUNT(DISTINCT month_start) AS n_months FROM fact_expenses
),
dept_cost AS (
    SELECT dept_id, SUM(amount_gbp) AS total_cost
    FROM fact_expenses GROUP BY dept_id
)
SELECT d.dept_name,
       d.function,
       ROUND(c.total_cost, 0)                                         AS total_cost_gbp,
       ROUND(c.total_cost / m.n_months, 0)                            AS avg_monthly_cost_gbp,
       d.monthly_budget_gbp,
       ROUND(c.total_cost / m.n_months / d.monthly_budget_gbp - 1, 3) AS variance_to_budget,
       RANK() OVER (ORDER BY c.total_cost DESC)                       AS cost_rank,
       ROUND(c.total_cost / SUM(c.total_cost) OVER (), 3)             AS share_of_total
FROM dept_cost c
JOIN dim_department d USING (dept_id)
CROSS JOIN months m
ORDER BY cost_rank
LIMIT 10;

-- name: q02_transactions_by_region
-- Q2. Which regions process the most transactions (and the most value)?
SELECT region,
       COUNT(*)                                                       AS transactions,
       ROUND(COUNT(*) * 1.0 / SUM(COUNT(*)) OVER (), 3)               AS share_of_volume,
       ROUND(SUM(amount_gbp) FILTER (WHERE status = 'Completed'), 0)  AS value_processed_gbp,
       ROUND(AVG(processing_minutes), 2)                              AS avg_processing_minutes
FROM fact_transactions
WHERE region <> 'Unknown'
GROUP BY region
ORDER BY transactions DESC;

-- name: q03_failure_rate_overall_and_by_type
-- Q3. What percentage of transactions fail? Overall, then by type and channel.
SELECT COALESCE(txn_type, '** ALL TYPES **')                                   AS txn_type,
       COUNT(*) FILTER (WHERE status <> 'Pending')                             AS finalised,
       COUNT(*) FILTER (WHERE status = 'Failed')                               AS failed,
       ROUND(COUNT(*) FILTER (WHERE status = 'Failed') * 1.0
             / COUNT(*) FILTER (WHERE status <> 'Pending'), 4)                 AS failure_rate
FROM fact_transactions
GROUP BY ROLLUP (txn_type)
ORDER BY txn_type = '** ALL TYPES **' DESC, failure_rate DESC;

-- name: q04_failure_rate_region_vs_company
-- Q3b. Failure rate by region compared with the rest of the company (subquery benchmark).
SELECT region,
       ROUND(AVG(is_failed::INT) FILTER (WHERE status <> 'Pending'), 4) AS failure_rate,
       ROUND((SELECT AVG(is_failed::INT) FROM fact_transactions x
              WHERE x.status <> 'Pending' AND x.region <> r.region), 4) AS rest_of_company,
       ROUND(AVG(is_failed::INT) FILTER (WHERE status <> 'Pending')
             / (SELECT AVG(is_failed::INT) FROM fact_transactions x
                WHERE x.status <> 'Pending' AND x.region <> r.region), 2) AS relative_risk
FROM fact_transactions r
WHERE region <> 'Unknown'
GROUP BY region
ORDER BY failure_rate DESC;

-- name: q05_departments_consistently_missing_sla
-- Q4. Which departments consistently miss their SLA targets?
-- "Consistently" = missed the target in at least half of the last 12 complete months.
WITH last12 AS (
    SELECT month_start FROM v_kpi_monthly WHERE is_complete_month
    ORDER BY month_start DESC LIMIT 12
),
proc AS (
    SELECT dept_name, 'Processing SLA (target 95%)' AS measure, month_start,
           processing_sla_rate AS rate, processing_sla_rate < 0.95 AS missed
    FROM v_kpi_dept_monthly WHERE month_start IN (SELECT month_start FROM last12)
),
srv AS (
    SELECT dept_name, 'Service SLA (target 90%)' AS measure, month_start,
           service_sla_rate AS rate, service_sla_rate < sla_target_rate AS missed
    FROM v_service_dept_monthly WHERE month_start IN (SELECT month_start FROM last12)
)
SELECT dept_name, measure,
       SUM(missed::INT)              AS months_missed_of_12,
       ROUND(AVG(rate), 3)           AS avg_rate,
       ROUND(MIN(rate), 3)           AS worst_month_rate
FROM (SELECT * FROM proc UNION ALL SELECT * FROM srv)
GROUP BY dept_name, measure
HAVING SUM(missed::INT) >= 6
ORDER BY months_missed_of_12 DESC, avg_rate;

-- name: q06_operational_trend_with_moving_average
-- Q5. How has operational performance changed over time? (MoM change + 3-month moving averages)
SELECT month_start,
       transactions,
       txn_growth_mom,
       ROUND(AVG(transactions) OVER w3, 0)              AS txn_3m_avg,
       failure_rate,
       ROUND(AVG(failure_rate) OVER w3, 4)              AS failure_rate_3m_avg,
       avg_processing_minutes,
       ROUND(AVG(avg_processing_minutes) OVER w3, 2)    AS processing_min_3m_avg,
       service_sla_rate,
       csat_rate
FROM v_kpi_monthly
WHERE is_complete_month
WINDOW w3 AS (ORDER BY month_start ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
ORDER BY month_start;

-- name: q07_north_processing_time_drift
-- Q5b. Year-on-year processing time by region for the same months (date-based comparison).
WITH m AS (
    SELECT region, month_start, avg_processing_minutes
    FROM v_kpi_region_monthly WHERE region <> 'Unknown'
)
SELECT cur.region,
       strftime(cur.month_start, '%b')                                   AS month,
       prev.avg_processing_minutes                                       AS minutes_2025,
       cur.avg_processing_minutes                                        AS minutes_2026,
       ROUND(cur.avg_processing_minutes / prev.avg_processing_minutes - 1, 3) AS yoy_change
FROM m cur
JOIN m prev ON prev.region = cur.region
           AND prev.month_start = cur.month_start - INTERVAL 1 YEAR
WHERE cur.month_start BETWEEN DATE '2026-06-01' AND DATE '2026-11-01'
ORDER BY cur.region, cur.month_start;

-- name: q08_cost_per_transaction_and_productivity
-- Q6. Cost efficiency and productivity of processing departments (last 6 complete months).
SELECT dept_name,
       SUM(transactions)                                    AS transactions,
       ROUND(SUM(cost_gbp), 0)                              AS cost_gbp,
       ROUND(SUM(cost_gbp) / SUM(transactions), 2)          AS cost_per_txn_gbp,
       ROUND(AVG(txns_per_fte), 1)                          AS avg_monthly_txns_per_fte,
       NTILE(4) OVER (ORDER BY SUM(cost_gbp) / SUM(transactions)) AS cost_quartile   -- 4 = most expensive
FROM v_kpi_dept_monthly
WHERE month_start BETWEEN DATE '2026-06-01' AND DATE '2026-11-01'
GROUP BY dept_name
ORDER BY cost_per_txn_gbp DESC;

-- name: q09_cost_growth_by_category
-- Q7. Which cost categories are growing fastest? (H2-2025 vs H2-2026, Jun-Nov)
WITH h AS (
    SELECT category,
           SUM(amount_gbp) FILTER (WHERE month_start BETWEEN DATE '2025-06-01' AND DATE '2025-11-01') AS cost_2025,
           SUM(amount_gbp) FILTER (WHERE month_start BETWEEN DATE '2026-06-01' AND DATE '2026-11-01') AS cost_2026
    FROM fact_expenses GROUP BY category
),
v AS (
    SELECT COUNT(*) FILTER (WHERE month_start BETWEEN DATE '2025-06-01' AND DATE '2025-11-01') AS txn_2025,
           COUNT(*) FILTER (WHERE month_start BETWEEN DATE '2026-06-01' AND DATE '2026-11-01') AS txn_2026
    FROM fact_transactions
)
SELECT category,
       ROUND(cost_2025, 0) AS cost_jun_nov_2025,
       ROUND(cost_2026, 0) AS cost_jun_nov_2026,
       ROUND(cost_2026 / cost_2025 - 1, 3) AS cost_growth,
       ROUND(v.txn_2026 * 1.0 / v.txn_2025 - 1, 3) AS volume_growth
FROM h CROSS JOIN v
ORDER BY cost_growth DESC;

-- name: q10_complaint_escalation_by_category
-- Q8. Which request categories escalate most and breach SLA most?
SELECT category,
       COUNT(*)                                                    AS requests,
       ROUND(AVG(escalated::INT), 3)                               AS escalation_rate,
       ROUND(AVG((NOT sla_met)::INT) FILTER (WHERE sla_met IS NOT NULL), 3) AS sla_breach_rate,
       ROUND(MEDIAN(resolution_hours), 1)                          AS median_resolution_hours,
       ROUND(AVG((csat_score >= 4)::INT) FILTER (WHERE csat_score IS NOT NULL), 3) AS csat_rate
FROM fact_service_requests
GROUP BY category
ORDER BY escalation_rate DESC;

-- name: q11_sla_breach_impact_on_csat
-- Q9. How much does an SLA breach hurt customer satisfaction?
SELECT CASE WHEN sla_met THEN 'Resolved within SLA' ELSE 'SLA breached' END AS outcome,
       escalated,
       COUNT(*)                                      AS responses,
       ROUND(AVG(csat_score), 2)                     AS avg_csat,
       ROUND(AVG((csat_score >= 4)::INT), 3)         AS csat_rate
FROM fact_service_requests
WHERE csat_score IS NOT NULL AND sla_met IS NOT NULL
GROUP BY ALL
ORDER BY outcome, escalated;

-- name: q12_exception_root_causes_north_vs_rest
-- Q10. Exception mix before/after the June 2026 change, North vs other regions (top 3 per group).
WITH e AS (
    SELECT CASE WHEN t.region = 'North' THEN 'North' ELSE 'Other regions' END AS area,
           CASE WHEN x.raised_at >= TIMESTAMP '2026-06-01' THEN '2: Jun-Dec 2026' ELSE '1: Jan 2025-May 2026' END AS period,
           x.exception_type
    FROM fact_exceptions x JOIN fact_transactions t USING (transaction_id)
),
g AS (
    SELECT area, period, exception_type, COUNT(*) AS exceptions FROM e GROUP BY ALL
)
SELECT area, period, exception_type, exceptions,
       ROUND(exceptions * 1.0 / SUM(exceptions) OVER (PARTITION BY area, period), 3) AS share_within_period
FROM g
QUALIFY RANK() OVER (PARTITION BY area, period ORDER BY exceptions DESC) <= 3
ORDER BY area, period, exceptions DESC;

-- name: q13_consecutive_months_missing_target
-- Q11. Gaps-and-islands: longest run of consecutive months each department missed its SLA target,
-- and whether that run is still ongoing.
WITH monthly AS (
    SELECT dept_name, month_start, processing_sla_rate < 0.95 AS missed
    FROM v_kpi_dept_monthly
    WHERE month_start <= DATE '2026-11-01'
    UNION ALL
    SELECT dept_name, month_start, service_sla_rate < sla_target_rate
    FROM v_service_dept_monthly
    WHERE month_start <= DATE '2026-11-01'
),
islands AS (
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY dept_name ORDER BY month_start)
         - ROW_NUMBER() OVER (PARTITION BY dept_name, missed ORDER BY month_start) AS grp
    FROM monthly
),
runs AS (
    SELECT dept_name, MIN(month_start) AS run_start, MAX(month_start) AS run_end, COUNT(*) AS months
    FROM islands WHERE missed GROUP BY dept_name, grp
)
SELECT dept_name, months AS longest_run_months, run_start, run_end,
       run_end = DATE '2026-11-01' AS still_ongoing
FROM runs
QUALIFY ROW_NUMBER() OVER (PARTITION BY dept_name ORDER BY months DESC, run_end DESC) = 1
ORDER BY longest_run_months DESC
LIMIT 8;
