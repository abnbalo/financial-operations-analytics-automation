-- =============================================================================
-- 01_schema.sql  |  FinServe Solutions analytics warehouse (DuckDB dialect)
-- Star schema: 3 dimensions + 4 facts + pipeline audit tables.
-- Written to be portable to PostgreSQL with minimal change (see README).
-- The pipeline drops and recreates these tables on every run (full refresh).
-- =============================================================================

DROP VIEW  IF EXISTS v_kpi_monthly;
DROP VIEW  IF EXISTS v_kpi_dept_monthly;
DROP VIEW  IF EXISTS v_kpi_region_monthly;
DROP VIEW  IF EXISTS v_service_dept_monthly;
DROP TABLE IF EXISTS fact_exceptions;
DROP TABLE IF EXISTS fact_expenses;
DROP TABLE IF EXISTS fact_service_requests;
DROP TABLE IF EXISTS fact_transactions;
DROP TABLE IF EXISTS dim_employee;
DROP TABLE IF EXISTS dim_customer;
DROP TABLE IF EXISTS dim_department;

-- ---------------------------------------------------------------- dimensions
CREATE TABLE dim_department (
    dept_id                 VARCHAR PRIMARY KEY,
    dept_name               VARCHAR NOT NULL,
    function                VARCHAR NOT NULL,
    region                  VARCHAR NOT NULL,
    planned_headcount       INTEGER NOT NULL,
    processing_sla_minutes  INTEGER,            -- NULL for non-processing departments
    monthly_budget_gbp      DECIMAL(12,2) NOT NULL,
    sla_target_pct          DECIMAL(5,2) NOT NULL
);

CREATE TABLE dim_customer (
    customer_id   VARCHAR PRIMARY KEY,
    segment       VARCHAR NOT NULL,
    region        VARCHAR NOT NULL,
    join_date     DATE,
    risk_rating   VARCHAR,
    is_active     BOOLEAN
);

CREATE TABLE dim_employee (
    employee_id   VARCHAR PRIMARY KEY,
    full_name     VARCHAR NOT NULL,
    dept_id       VARCHAR NOT NULL REFERENCES dim_department(dept_id),
    role          VARCHAR,
    hire_date     DATE,
    fte           DECIMAL(3,2)
);

-- ---------------------------------------------------------------------- facts
CREATE TABLE fact_transactions (
    transaction_id        VARCHAR PRIMARY KEY,
    customer_id           VARCHAR,              -- NULL allowed: flagged by rule TXN-03
    txn_timestamp         TIMESTAMP NOT NULL,
    txn_date              DATE NOT NULL,
    week_start            DATE NOT NULL,        -- ISO week, Monday
    month_start           DATE NOT NULL,
    txn_type              VARCHAR NOT NULL,
    channel               VARCHAR NOT NULL,
    amount_gbp            DECIMAL(14,2) NOT NULL,
    status                VARCHAR NOT NULL,     -- Completed | Failed | Reversed | Pending
    processing_minutes    DECIMAL(8,1),
    processed_timestamp   TIMESTAMP,
    processing_dept_id    VARCHAR NOT NULL REFERENCES dim_department(dept_id),
    employee_id           VARCHAR,
    region                VARCHAR NOT NULL,     -- region of processing department (Central -> customer region)
    is_failed             BOOLEAN NOT NULL,
    within_sla            BOOLEAN,              -- NULL while pending
    dq_flags              VARCHAR               -- semicolon list of non-blocking rule IDs
);

CREATE TABLE fact_service_requests (
    request_id              VARCHAR PRIMARY KEY,
    customer_id             VARCHAR,
    opened_at               TIMESTAMP NOT NULL,
    resolved_at             TIMESTAMP,
    opened_date             DATE NOT NULL,
    week_start              DATE NOT NULL,
    month_start             DATE NOT NULL,
    category                VARCHAR NOT NULL,
    priority                VARCHAR NOT NULL,
    channel                 VARCHAR NOT NULL,
    dept_id                 VARCHAR NOT NULL REFERENCES dim_department(dept_id),
    region                  VARCHAR NOT NULL,
    assigned_employee_id    VARCHAR,
    status                  VARCHAR NOT NULL,
    is_open                 BOOLEAN NOT NULL,
    escalated               BOOLEAN NOT NULL,
    sla_hours               INTEGER NOT NULL,
    resolution_hours        DECIMAL(10,2),       -- NULL if open or timestamps invalid
    sla_met                 BOOLEAN,             -- NULL if open or timestamps invalid
    csat_score              INTEGER,
    dq_flags                VARCHAR
);

CREATE TABLE fact_expenses (
    expense_id      VARCHAR PRIMARY KEY,
    dept_id         VARCHAR NOT NULL REFERENCES dim_department(dept_id),
    expense_date    DATE NOT NULL,
    month_start     DATE NOT NULL,
    category        VARCHAR NOT NULL,
    amount_gbp      DECIMAL(12,2) NOT NULL,
    supplier_type   VARCHAR,
    approved_by     VARCHAR
);

CREATE TABLE fact_exceptions (
    exception_id     VARCHAR PRIMARY KEY,
    transaction_id   VARCHAR NOT NULL REFERENCES fact_transactions(transaction_id),
    raised_at        TIMESTAMP NOT NULL,
    exception_type   VARCHAR NOT NULL,
    severity         VARCHAR NOT NULL,
    dept_id          VARCHAR REFERENCES dim_department(dept_id),
    resolved_at      TIMESTAMP,
    hours_to_resolve DECIMAL(10,2)
);

-- ------------------------------------------------------------ audit / lineage
CREATE TABLE IF NOT EXISTS etl_run_log (
    run_id            VARCHAR,
    started_at        TIMESTAMP,
    finished_at       TIMESTAMP,
    status            VARCHAR,
    seconds_total     DOUBLE,
    rows_in           BIGINT,
    rows_loaded       BIGINT,
    rows_rejected     BIGINT,
    issues_flagged    BIGINT,
    files_ingested    VARCHAR
);

CREATE TABLE IF NOT EXISTS etl_dq_issues (
    run_id        VARCHAR,
    source_table  VARCHAR,
    record_id     VARCHAR,
    rule_id       VARCHAR,
    rule_name     VARCHAR,
    action        VARCHAR,       -- removed | rejected | corrected | flagged
    detail        VARCHAR
);
