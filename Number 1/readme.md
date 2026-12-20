# Lion Parcel Data Engineer Assessment — Task 1

Dockerized hourly ELT pipeline using **Apache Airflow** to move `retail_transactions` from a source **PostgreSQL** database into a **PostgreSQL Data Warehouse**, with incremental watermark loading and **soft-delete synchronization**.

---

## Overview

- **Source DB:** PostgreSQL (`postgres-source`, host port `5432`, db `lion_source`, user `source`)
- **Data Warehouse:** PostgreSQL (`postgres-dw`, host port `5433`, db `lion_dw`, user `dw`)
- **Orchestrator:** Apache Airflow 2.9.3 (`http://localhost:8080`, user `admin`, password `admin`)
- **Schedule:** Hourly (`0 * * * *`), anchored to `Asia/Jakarta`, starting at `01:00` WIB.
- **Initial DAG State:** Paused on creation (toggle OFF) until manually enabled.

### Target Table (8 columns from assessment DDL)
`dw.retail_transactions`:
`id, customer_id, last_status, pos_origin, pos_destination, created_at, updated_at, deleted_at`

---

## Soft Delete Strategy (Question 1.2)

When a receipt is marked `DONE`, the source sets `deleted_at = NOW()` instead of physically deleting the row.

| Step | Logic |
|---|---|
| **Extract** | Pulls rows where `updated_at > watermark OR deleted_at > watermark` (captures inserts, updates, and soft deletes). |
| **Merge (UPSERT)** | `INSERT ... ON CONFLICT (id) DO UPDATE` copies `deleted_at` through; **no `DELETE` statement** is ever executed. |
| **History / Audit** | Soft-deleted rows remain in `dw.retail_transactions` forever. Active-only queries use `WHERE deleted_at IS NULL`. |
| **Watermark** | Advances to `GREATEST(last_watermark, MAX(updated_at), MAX(deleted_at))`. |
| **Verification** | `verify_sync` fails the run if source and DW differ in total count or soft-deleted count. |

---


## How to use

1. **Run and build Docker**
   - Run Docker in local
   - In terminal run command `docker compose up -d --build`
   - Check if all container status running or not with command `docker compose ps`
   - Data in data source and data warehouse are still empty, initially some of tables has no data at all.

3. **Open Airflow and test run**
   - Go to browser and type `localhost:8080` as it will redirect you to airflow web server that is running on your local machine through docker, login with default authentication username:admin and passwd: admin and later you will see existed dag pipeline that is turned off. Go manually turn it on and it will run by first attempt and rerun again each every hour.

2. **Connect to database with database management tool**
   - Install and run dbeaver or any database management tool to access postgresql database from docker. Connect to database source and warehouse accordingly given from port of its container.
   - Go inspect every tables existed in data source and warehouse, as most of them are still empty. We can test it manually by inputting our query to insert some data and test by rerunning DAG pipelien in airflow if the applied logic is already correct or not.
---

## Project Structure

```text
.
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .gitignore
├── README.md
├── dags/
│   └── retail_transactions_etl.py
└── scripts/
    ├── init_source.sql
    ├── init_dw.sql
    └── seed_source.py