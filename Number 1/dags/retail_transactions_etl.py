"""Hourly ELT: source.retail_transactions -> dw.retail_transactions.

Soft delete strategy:
  - The source never physically deletes rows; it only sets deleted_at.
  - Incremental extract picks up rows where updated_at OR deleted_at moved
    past the stored watermark, so soft deletes are always captured.
  - The merge is an idempotent INSERT ... ON CONFLICT (id) DO UPDATE that
    copies deleted_at through, so the DW row is preserved (never removed)
    while staying in sync with the source for BI / auditing.

Timezone: Asia/Jakarta (UTC+7).
Start time: anchored at 01:00 Asia/Jakarta.
Paused on creation: DAG starts paused until manually turned on.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import pendulum
from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.providers.postgres.hooks.postgres import PostgresHook
from airflow.timetables.trigger import CronTriggerTimetable
from psycopg2.extras import execute_values

log = logging.getLogger(__name__)

PIPELINE_NAME = "retail_transactions_hourly_etl"
SOURCE_CONN_ID = "source_db"
DW_CONN_ID = "dw_db"

JAKARTA_TZ = pendulum.timezone("Asia/Jakarta")

COLUMNS = (
    "id",
    "customer_id",
    "last_status",
    "pos_origin",
    "pos_destination",
    "created_at",
    "updated_at",
    "deleted_at",
)
COLUMNS_SQL = ", ".join(COLUMNS)

EXTRACT_SQL = f"""
    SELECT {COLUMNS_SQL}
    FROM retail_transactions
    WHERE updated_at > %s
       OR deleted_at > %s
"""

MERGE_SQL = f"""
    INSERT INTO dw.retail_transactions AS tgt ({COLUMNS_SQL})
    SELECT {COLUMNS_SQL}
    FROM staging.retail_transactions
    ON CONFLICT (id) DO UPDATE SET
        customer_id     = EXCLUDED.customer_id,
        last_status     = EXCLUDED.last_status,
        pos_origin      = EXCLUDED.pos_origin,
        pos_destination = EXCLUDED.pos_destination,
        created_at      = EXCLUDED.created_at,
        updated_at      = EXCLUDED.updated_at,
        deleted_at      = EXCLUDED.deleted_at
    WHERE EXCLUDED.updated_at >= tgt.updated_at
       OR (EXCLUDED.deleted_at IS NOT NULL AND tgt.deleted_at IS NULL)
"""


def extract_load_staging(**_) -> None:
    """Read the watermark, pull changed rows from source, load to staging."""
    source = PostgresHook(postgres_conn_id=SOURCE_CONN_ID)
    dw = PostgresHook(postgres_conn_id=DW_CONN_ID)

    with dw.get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT last_watermark FROM etl.control_watermark WHERE pipeline_name = %s",
            (PIPELINE_NAME,),
        )
        row = cur.fetchone()
    watermark = row[0] if row else datetime(1970, 1, 1, tzinfo=timezone.utc)

    with source.get_conn() as conn, conn.cursor() as cur:
        cur.execute(EXTRACT_SQL, (watermark, watermark))
        rows = cur.fetchall()

    with dw.get_conn() as conn, conn.cursor() as cur:
        cur.execute("TRUNCATE TABLE staging.retail_transactions")
        if rows:
            execute_values(
                cur,
                f"INSERT INTO staging.retail_transactions ({COLUMNS_SQL}) VALUES %s",
                rows,
            )

    log.info("Extracted %s changed row(s) since watermark %s", len(rows), watermark)


def merge_to_dw(**_) -> None:
    """Idempotent UPSERT from staging into dw.retail_transactions."""
    dw = PostgresHook(postgres_conn_id=DW_CONN_ID)

    with dw.get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM staging.retail_transactions")
        staged = cur.fetchone()[0]

        if staged == 0:
            log.info("Staging is empty - nothing to merge")
            return

        cur.execute(MERGE_SQL)
        log.info("Merged %s staged row(s) into dw.retail_transactions", staged)


def update_watermark(**_) -> None:
    """Advance the watermark to the newest updated_at / deleted_at seen."""
    dw = PostgresHook(postgres_conn_id=DW_CONN_ID)

    with dw.get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO etl.control_watermark (pipeline_name, last_watermark) "
            "VALUES (%s, TIMESTAMPTZ '1970-01-01 00:00:00+00') "
            "ON CONFLICT (pipeline_name) DO NOTHING",
            (PIPELINE_NAME,),
        )
        cur.execute(
            """
            UPDATE etl.control_watermark
            SET last_watermark = GREATEST(
                last_watermark,
                COALESCE(
                    (SELECT MAX(updated_at) FROM staging.retail_transactions),
                    last_watermark
                ),
                COALESCE(
                    (SELECT MAX(deleted_at) FROM staging.retail_transactions),
                    last_watermark
                )
            )
            WHERE pipeline_name = %s
            RETURNING last_watermark
            """,
            (PIPELINE_NAME,),
        )
        new_watermark = cur.fetchone()[0]

    log.info("Watermark advanced to %s", new_watermark)


def verify_sync(**_) -> None:
    """Fail the run if source and DW are out of sync (incl. soft-deleted rows)."""
    source = PostgresHook(postgres_conn_id=SOURCE_CONN_ID)
    dw = PostgresHook(postgres_conn_id=DW_CONN_ID)

    with source.get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*), COUNT(*) FILTER (WHERE deleted_at IS NOT NULL) "
            "FROM retail_transactions"
        )
        src_total, src_deleted = cur.fetchone()

    with dw.get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*), COUNT(*) FILTER (WHERE deleted_at IS NOT NULL) "
            "FROM dw.retail_transactions"
        )
        dw_total, dw_deleted = cur.fetchone()

    log.info(
        "source total=%s deleted=%s | dw total=%s deleted=%s",
        src_total, src_deleted, dw_total, dw_deleted,
    )

    if src_total != dw_total or src_deleted != dw_deleted:
        raise ValueError(
            f"Source and DW are out of sync: "
            f"source(total={src_total}, deleted={src_deleted}) vs "
            f"dw(total={dw_total}, deleted={dw_deleted})"
        )


with DAG(
    dag_id="retail_transactions_hourly_etl",
    description="Hourly ELT of retail_transactions into the data warehouse (soft-delete aware)",
    default_args={
        "owner": "data-engineering",
        "retries": 2,
        "retry_delay": timedelta(minutes=2),
        "depends_on_past": False,
    },
    # Triggers at exact top of each hour in Asia/Jakarta.
    # Next Run in UI equals the actual execution time.
    schedule=CronTriggerTimetable(
        "0 * * * *",
        timezone=JAKARTA_TZ,
    ),
    # Anchored to start at 01:00 Asia/Jakarta.
    start_date=pendulum.datetime(2024, 1, 1, 1, 0, tz="Asia/Jakarta"),
    catchup=False,
    max_active_runs=1,
    # Keep DAG paused when first created; user must turn it on manually.
    is_paused_upon_creation=True,
    tags=["lion-parcel", "retail-transactions", "elt"],
) as dag:

    t_extract = PythonOperator(
        task_id="extract_load_staging",
        python_callable=extract_load_staging,
    )

    t_merge = PythonOperator(
        task_id="merge_to_dw",
        python_callable=merge_to_dw,
    )

    t_watermark = PythonOperator(
        task_id="update_watermark",
        python_callable=update_watermark,
    )

    t_verify = PythonOperator(
        task_id="verify_sync",
        python_callable=verify_sync,
    )

    t_extract >> t_merge >> t_watermark >> t_verify