-- =============================================================================
-- 04_data_quality_checks.sql  |  Post-load assertions on the warehouse.
-- Every check should return 0 failing rows. The runner prints PASS/FAIL.
-- These are independent of the pipeline's own rules: they test the RESULT.
-- =============================================================================

-- name: dq01_duplicate_transaction_ids
SELECT transaction_id, COUNT(*) AS n FROM fact_transactions GROUP BY 1 HAVING COUNT(*) > 1;

-- name: dq02_negative_non_refund_amounts
SELECT transaction_id, txn_type, amount_gbp FROM fact_transactions
WHERE amount_gbp < 0 AND txn_type <> 'Refund';

-- name: dq03_future_or_out_of_range_dates
SELECT transaction_id, txn_timestamp FROM fact_transactions
WHERE txn_timestamp > TIMESTAMP '2026-12-13 23:59:59' OR txn_timestamp < TIMESTAMP '2025-01-01';

-- name: dq04_transactions_without_valid_department
SELECT t.transaction_id FROM fact_transactions t
LEFT JOIN dim_department d ON d.dept_id = t.processing_dept_id WHERE d.dept_id IS NULL;

-- name: dq05_non_standard_categories
SELECT 'status' AS field, status AS value FROM fact_transactions
WHERE status NOT IN ('Completed', 'Failed', 'Reversed', 'Pending')
UNION ALL
SELECT 'channel', channel FROM fact_transactions WHERE channel NOT IN ('Mobile', 'Online', 'Branch', 'Phone')
UNION ALL
SELECT 'category', category FROM fact_service_requests
WHERE category NOT IN ('Account Query', 'Card Issue', 'Payment Issue', 'Complaint', 'Fraud Report', 'Loan Enquiry');

-- name: dq06_negative_resolution_times
SELECT request_id, resolution_hours FROM fact_service_requests WHERE resolution_hours < 0;

-- name: dq07_orphan_exceptions
SELECT e.exception_id FROM fact_exceptions e
LEFT JOIN fact_transactions t USING (transaction_id) WHERE t.transaction_id IS NULL;

-- name: dq08_expenses_without_department
SELECT expense_id FROM fact_expenses x
LEFT JOIN dim_department d USING (dept_id) WHERE d.dept_id IS NULL;

-- name: dq09_reconciliation_completed_status_has_timestamp
SELECT transaction_id FROM fact_transactions
WHERE status IN ('Completed', 'Failed') AND processed_timestamp IS NULL;

-- name: dq10_kpi_reconciliation_monthly_vs_fact
-- Sum of monthly KPI view must equal row count in the fact table.
SELECT (SELECT SUM(transactions) FROM v_kpi_monthly) AS kpi_total,
       (SELECT COUNT(*) FROM fact_transactions)      AS fact_total
WHERE (SELECT SUM(transactions) FROM v_kpi_monthly) <> (SELECT COUNT(*) FROM fact_transactions);
