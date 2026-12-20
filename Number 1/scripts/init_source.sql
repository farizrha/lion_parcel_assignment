-- Source operational database: retail_transactions
CREATE TABLE IF NOT EXISTS retail_transactions (
    id              VARCHAR(64) PRIMARY KEY,          -- receipt id
    customer_id     BIGINT      NOT NULL,
    last_status     VARCHAR(50),                      -- last status of the package
    pos_origin      VARCHAR(50),
    pos_destination VARCHAR(50),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ                       -- filled when receipt is DONE then deleted
);

CREATE INDEX IF NOT EXISTS idx_rt_updated_at ON retail_transactions (updated_at);
CREATE INDEX IF NOT EXISTS idx_rt_deleted_at ON retail_transactions (deleted_at);