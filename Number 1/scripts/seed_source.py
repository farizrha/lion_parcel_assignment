#!/usr/bin/env python3
"""Seed dummy retail_transactions rows into the source database.

Run inside the Airflow container:
    docker compose exec airflow-scheduler python /opt/airflow/scripts/seed_source.py
"""
import os
import random
from datetime import datetime, timedelta, timezone

import psycopg2
from psycopg2.extras import execute_values

random.seed(42)

DB = dict(
    host=os.getenv("SOURCE_DB_HOST", "postgres-source"),
    port=int(os.getenv("SOURCE_DB_PORT", "5432")),
    user=os.getenv("SOURCE_DB_USER", "source"),
    password=os.getenv("SOURCE_DB_PASSWORD", "source"),
    dbname=os.getenv("SOURCE_DB_NAME", "lion_source"),
)

N_ROWS = 500
CITIES = [
    "JAKARTA", "BANDUNG", "SURABAYA", "MEDAN", "SEMARANG",
    "YOGYAKARTA", "DENPASAR", "MAKASSAR", "PALEMBANG", "BALIKPAPAN",
]
STATUSES = ["CREATED", "IN_TRANSIT", "DELIVERED", "DONE"]


def build_rows():
    now = datetime.now(timezone.utc)
    rows = []
    for i in range(1, N_ROWS + 1):
        created_at = now - timedelta(
            days=random.randint(1, 90),
            hours=random.randint(0, 23),
            minutes=random.randint(0, 59),
        )
        last_status = random.choice(STATUSES)

        updated_at = created_at + timedelta(hours=random.randint(1, 48))
        if updated_at > now:
            updated_at = now

        # "deleted" = soft delete: row stays, deleted_at is filled when status is DONE
        deleted_at = None
        if last_status == "DONE":
            deleted_at = updated_at + timedelta(minutes=random.randint(1, 120))
            if deleted_at > now:
                deleted_at = now

        origin = random.choice(CITIES)
        destination = random.choice(CITIES)
        while destination == origin:
            destination = random.choice(CITIES)

        rows.append((
            f"LP-{i:06d}",
            random.randint(1, 200),
            last_status,
            origin,
            destination,
            created_at,
            updated_at,
            deleted_at,
        ))
    return rows


def main():
    rows = build_rows()
    conn = psycopg2.connect(**DB)
    try:
        with conn, conn.cursor() as cur:
            execute_values(
                cur,
                """
                INSERT INTO retail_transactions
                    (id, customer_id, last_status, pos_origin, pos_destination,
                     created_at, updated_at, deleted_at)
                VALUES %s
                ON CONFLICT (id) DO NOTHING
                """,
                rows,
            )
    finally:
        conn.close()
    print(f"Seeded {len(rows)} dummy rows into source retail_transactions")


if __name__ == "__main__":
    main()