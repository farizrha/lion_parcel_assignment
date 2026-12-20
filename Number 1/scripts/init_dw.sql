-- Data warehouse database
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS dw;
CREATE SCHEMA IF NOT EXISTS etl;

-- Target table: identical 8 columns as the DDL attached in the assessment
CREATE TABLE IF NOT EXISTS dw.retail_transactions (
    id              VARCHAR(64) PRIMARY KEY,          -- receipt id
    customer_id     BIGINT,
    last_status     VARCHAR(50),
    pos_origin      VARCHAR(50),
    pos_destination VARCHAR(50),
    created_at      TIMESTAMPTZ,
    updated_at      TIMESTAMPTZ,
    deleted_at      TIMESTAMPTZ
);

-- Staging table (same shape, truncated every run)
CREATE TABLE IF NOT EXISTS staging.retail_transactions (
    LIKE dw.retail_transactions
);

-- Watermark table for incremental loads
CREATE TABLE IF NOT EXISTS etl.control_watermark (
    pipeline_name  VARCHAR(100) PRIMARY KEY,
    last_watermark TIMESTAMPTZ NOT NULL
);

INSERT INTO etl.control_watermark (pipeline_name, last_watermark)
VALUES ('retail_transactions_hourly_etl', TIMESTAMPTZ '1970-01-01 00:00:00+00')
ON CONFLICT (pipeline_name) DO NOTHING;