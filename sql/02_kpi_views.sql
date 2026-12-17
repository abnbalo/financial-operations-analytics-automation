-- =============================================================================
-- 02_kpi_views.sql  |  KPI layer. One definition of every KPI, reused by the
-- weekly report, the dashboards and the Tableau extracts, so all departments
-- report the same numbers (addresses challenge #4: inconsistent reporting).
-- KPI definitions are documented in docs/04_data_dictionary.md (section 3).
-- =============================================================================

-- Organisation-level monthly KPIs ------------------------------------------------
CREATE OR REPLACE VIEW v_kpi_monthly AS
WITH txn AS (
    SELECT month_start,
           COUNT(*)                                                    AS transactions,
           COUNT(*) FILTER (WHERE status = 'Completed')                AS completed,
           COUNT(*) FILTER (WHERE status = 'Failed')                   AS failed,
           COUNT(*) FILTER (WHERE status = 'Pending')                  AS pending,
           COUNT(*) FILTER (WHERE status <> 'Pending')                 AS finalised,
           AVG(processing_minutes) FILTER (WHERE status <> 'Pending')  AS avg_processing_minutes,
           AVG(CASE WHEN within_sla THEN 1.0 ELSE 0.0 END)
               FILTER (WHERE within_sla IS NOT NULL)                   AS processing_sla_rate,
           SUM(amount_gbp) FILTER (WHERE status = 'Completed')         AS value_processed_gbp
    FROM fact_transactions
    GROUP BY month_start
),
sr AS (
    SELECT month_start,
           COUNT(*)                                                        AS service_requests,
           COUNT(*) FILTER (WHERE category = 'Complaint')                  AS complaints,
           AVG(CASE WHEN sla_met THEN 1.0 ELSE 0.0 END)
               FILTER (WHERE sla_met IS NOT NULL)                          AS service_sla_rate,
           AVG(resolution_hours)                                           AS avg_resolution_hours,
           AVG(CASE WHEN csat_score >= 4 THEN 1.0 ELSE 0.0 END)
               FILTER (WHERE csat_score IS NOT NULL)                       AS csat_rate,
           AVG(CASE WHEN escalated THEN 1.0 ELSE 0.0 END)                  AS escalation_rate
    FROM fact_service_requests
    GROUP BY month_start
),
cost AS (
    SELECT month_start, SUM(amount_gbp) AS operating_cost_gbp
    FROM fact_expenses GROUP BY month_start
)
SELECT t.month_start,
       t.transactions,
       t.completed,
       t.failed,
       t.pending,
       ROUND(t.completed::DOUBLE / NULLIF(t.finalised, 0), 4)                  AS success_rate,
       ROUND(t.failed::DOUBLE    / NULLIF(t.finalised, 0), 4)                  AS failure_rate,
       ROUND(t.avg_processing_minutes, 2)                                      AS avg_processing_minutes,
       ROUND(t.processing_sla_rate, 4)                                         AS processing_sla_rate,
       ROUND(t.value_processed_gbp, 2)                                         AS value_processed_gbp,
       ROUND(c.operating_cost_gbp, 2)                                          AS operating_cost_gbp,
       ROUND(c.operating_cost_gbp / NULLIF(t.completed, 0), 2)                 AS cost_per_completed_txn_gbp,
       s.service_requests,
       s.complaints,
       ROUND(s.service_sla_rate, 4)                                            AS service_sla_rate,
       ROUND(s.avg_resolution_hours, 2)                                        AS avg_resolution_hours,
       ROUND(s.csat_rate, 4)                                                   AS csat_rate,
       ROUND(s.escalation_rate, 4)                                             AS escalation_rate,
       ROUND(t.transactions::DOUBLE / LAG(t.transactions) OVER (ORDER BY t.month_start) - 1, 4)
                                                                               AS txn_growth_mom,
       (t.month_start + INTERVAL 1 MONTH - INTERVAL 1 DAY)
           <= (SELECT MAX(txn_date) FROM fact_transactions)                    AS is_complete_month
FROM txn t
LEFT JOIN sr   s USING (month_start)
LEFT JOIN cost c USING (month_start)
ORDER BY t.month_start;

-- Processing-department monthly KPIs --------------------------------------------
CREATE OR REPLACE VIEW v_kpi_dept_monthly AS
WITH fte AS (
    SELECT dept_id, SUM(fte) AS fte FROM dim_employee GROUP BY dept_id
),
txn AS (
    SELECT processing_dept_id AS dept_id, month_start,
           COUNT(*)                                                    AS transactions,
           COUNT(*) FILTER (WHERE status = 'Failed')                   AS failed,
           COUNT(*) FILTER (WHERE status = 'Pending')                  AS pending,
           COUNT(*) FILTER (WHERE status <> 'Pending')                 AS finalised,
           AVG(processing_minutes) FILTER (WHERE status <> 'Pending')  AS avg_processing_minutes,
           AVG(CASE WHEN within_sla THEN 1.0 ELSE 0.0 END)
               FILTER (WHERE within_sla IS NOT NULL)                   AS processing_sla_rate
    FROM fact_transactions
    GROUP BY 1, 2
),
cost AS (
    SELECT dept_id, month_start, SUM(amount_gbp) AS cost_gbp
    FROM fact_expenses GROUP BY 1, 2
)
SELECT d.dept_id, d.dept_name, d.function, d.region, t.month_start,
       t.transactions, t.failed, t.pending,
       ROUND(t.failed::DOUBLE / NULLIF(t.finalised, 0), 4)          AS failure_rate,
       ROUND(t.avg_processing_minutes, 2)                           AS avg_processing_minutes,
       ROUND(t.processing_sla_rate, 4)                              AS processing_sla_rate,
       ROUND(c.cost_gbp, 2)                                         AS cost_gbp,
       ROUND(c.cost_gbp / NULLIF(t.transactions, 0), 2)             AS cost_per_txn_gbp,
       ROUND(t.transactions / NULLIF(f.fte, 0), 1)                  AS txns_per_fte
FROM txn t
JOIN dim_department d USING (dept_id)
LEFT JOIN cost c ON c.dept_id = t.dept_id AND c.month_start = t.month_start
LEFT JOIN fte  f ON f.dept_id = t.dept_id
ORDER BY d.dept_id, t.month_start;

-- Region monthly KPIs (transactions + service) ----------------------------------
CREATE OR REPLACE VIEW v_kpi_region_monthly AS
WITH t AS (
    SELECT region, month_start,
           COUNT(*) AS transactions,
           COUNT(*) FILTER (WHERE status = 'Failed') AS failed,
           COUNT(*) FILTER (WHERE status <> 'Pending') AS finalised,
           AVG(processing_minutes) FILTER (WHERE status <> 'Pending') AS avg_processing_minutes,
           AVG(CASE WHEN within_sla THEN 1.0 ELSE 0.0 END) FILTER (WHERE within_sla IS NOT NULL) AS processing_sla_rate
    FROM fact_transactions GROUP BY 1, 2
),
s AS (
    SELECT region, month_start,
           COUNT(*) AS service_requests,
           AVG(CASE WHEN sla_met THEN 1.0 ELSE 0.0 END) FILTER (WHERE sla_met IS NOT NULL) AS service_sla_rate,
           AVG(CASE WHEN csat_score >= 4 THEN 1.0 ELSE 0.0 END) FILTER (WHERE csat_score IS NOT NULL) AS csat_rate
    FROM fact_service_requests GROUP BY 1, 2
)
SELECT t.region, t.month_start, t.transactions, t.failed,
       ROUND(t.failed::DOUBLE / NULLIF(t.finalised, 0), 4) AS failure_rate,
       ROUND(t.avg_processing_minutes, 2) AS avg_processing_minutes,
       ROUND(t.processing_sla_rate, 4) AS processing_sla_rate,
       s.service_requests,
       ROUND(s.service_sla_rate, 4) AS service_sla_rate,
       ROUND(s.csat_rate, 4) AS csat_rate
FROM t LEFT JOIN s USING (region, month_start)
ORDER BY t.region, t.month_start;

-- Customer-service department monthly KPIs -------------------------------------
CREATE OR REPLACE VIEW v_service_dept_monthly AS
SELECT d.dept_id, d.dept_name, d.region, r.month_start,
       COUNT(*)                                                                   AS requests,
       COUNT(*) FILTER (WHERE r.is_open)                                          AS open_requests,
       COUNT(*) FILTER (WHERE r.sla_met = FALSE)                                  AS sla_breaches,
       ROUND(AVG(CASE WHEN r.sla_met THEN 1.0 ELSE 0.0 END)
             FILTER (WHERE r.sla_met IS NOT NULL), 4)                             AS service_sla_rate,
       ROUND(AVG(r.resolution_hours), 2)                                          AS avg_resolution_hours,
       ROUND(AVG(CASE WHEN r.escalated THEN 1.0 ELSE 0.0 END), 4)                 AS escalation_rate,
       ROUND(AVG(CASE WHEN r.csat_score >= 4 THEN 1.0 ELSE 0.0 END)
             FILTER (WHERE r.csat_score IS NOT NULL), 4)                          AS csat_rate,
       d.sla_target_pct / 100.0                                                   AS sla_target_rate
FROM fact_service_requests r
JOIN dim_department d USING (dept_id)
GROUP BY ALL
ORDER BY d.dept_id, r.month_start;
