# -*- coding: utf-8 -*-
"""
Migrate pwa_dma schema tables from source (192.168.242.38, WIN874, PG 9.4)
to target (10.250.230.81, UTF-8, PG 16).

Tables: dma_boundary, dma_boundary_backup
Re-runnable: CREATE IF NOT EXISTS + TRUNCATE before INSERT.
Indexes created after data load for performance.
"""

import os
import sys
from time import time, ctime

import psycopg2
import psycopg2.extras

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config.db_config import get_pg_config, get_pg_gisdata_config
from config.logger_config import setup_logger

logger = setup_logger('migrate_dma_to_gisdata')

BATCH_SIZE = 5000

# ============================================================================
# DDL Templates
# ============================================================================

DDL_DMA_BOUNDARY = """
CREATE TABLE IF NOT EXISTS pwa_dma.dma_boundary (
    ogc_fid SERIAL PRIMARY KEY,
    dma_id int4,
    pwa_code varchar(7),
    dma_no varchar(10),
    dma_name varchar(100),
    remark varchar(200),
    prefix_dma_no varchar(5),
    run_dma_no varchar(5),
    wkb_geometry geometry,
    sld_color_fill varchar(10),
    sld_color_stroke varchar(10),
    uid_insert varchar(25),
    uname_insert varchar(255),
    date_insert timestamp(0),
    mt_count int8
);
"""

IDX_DMA_BOUNDARY = """
CREATE INDEX IF NOT EXISTS dma_clean_wkb_geometry_idx ON pwa_dma.dma_boundary USING gist (wkb_geometry);
"""

DDL_DMA_BOUNDARY_BACKUP = """
CREATE TABLE IF NOT EXISTS pwa_dma.dma_boundary_backup (
    ogc_fid SERIAL PRIMARY KEY,
    dma_id int4,
    pwa_code varchar(7),
    dma_no varchar(10),
    dma_name varchar(100),
    remark varchar(200),
    prefix_dma_no varchar(5),
    run_dma_no varchar(5),
    wkb_geometry geometry,
    uid_insert varchar(25),
    uname_insert varchar(255),
    date_insert timestamp(6),
    sld_color_fill varchar(10),
    sld_color_stroke varchar(10),
    date_backup timestamp(0)
);
"""

IDX_DMA_BOUNDARY_BACKUP = """
CREATE INDEX IF NOT EXISTS dma_boundary_wkb_geometry_geom_idx_copy1 ON pwa_dma.dma_boundary_backup USING gist (wkb_geometry);
"""

# Table configs
TABLE_TYPES = [
    {
        "name": "dma_boundary",
        "ddl": DDL_DMA_BOUNDARY,
        "idx": IDX_DMA_BOUNDARY,
        "cols": [
            "dma_id", "pwa_code", "dma_no", "dma_name", "remark",
            "prefix_dma_no", "run_dma_no", "wkb_geometry",
            "sld_color_fill", "sld_color_stroke",
            "uid_insert", "uname_insert", "date_insert", "mt_count",
        ],
    },
    {
        "name": "dma_boundary_backup",
        "ddl": DDL_DMA_BOUNDARY_BACKUP,
        "idx": IDX_DMA_BOUNDARY_BACKUP,
        "cols": [
            "dma_id", "pwa_code", "dma_no", "dma_name", "remark",
            "prefix_dma_no", "run_dma_no", "wkb_geometry",
            "uid_insert", "uname_insert", "date_insert",
            "sld_color_fill", "sld_color_stroke", "date_backup",
        ],
    },
]


# ============================================================================
# Migration Logic
# ============================================================================

def migrate_table(src_cur, tgt_conn, tgt_cur, table_type):
    """Migrate a single table from source to target."""
    tbl = f"pwa_dma.{table_type['name']}"
    cols = table_type["cols"]
    col_list = ", ".join(cols)

    # 1. Create table on target (if not exists)
    logger.info(f"[{tbl}] Creating table if not exists...")
    tgt_cur.execute(table_type["ddl"])
    tgt_conn.commit()

    # 2. Truncate table on target
    logger.info(f"[{tbl}] Truncating table...")
    tgt_cur.execute(f"TRUNCATE TABLE {tbl} RESTART IDENTITY")
    tgt_conn.commit()

    # 3. Count rows on source
    try:
        src_cur.execute(f"SELECT COUNT(*) FROM {tbl}")
        total = src_cur.fetchone()[0]
    except Exception as e:
        logger.warning(f"[{tbl}] Source table not found or error: {e}")
        src_cur.connection.rollback()
        return 0

    if total == 0:
        logger.info(f"[{tbl}] Empty table, skipping data copy.")
        tgt_cur.execute(table_type["idx"])
        tgt_conn.commit()
        return 0

    logger.info(f"[{tbl}] Migrating {total} rows...")

    # 4. Fetch and batch insert
    src_cur.execute(f"SELECT {col_list} FROM {tbl}")

    inserted = 0
    while True:
        rows = src_cur.fetchmany(BATCH_SIZE)
        if not rows:
            break
        insert_sql = f"INSERT INTO {tbl} ({col_list}) VALUES %s"
        psycopg2.extras.execute_values(tgt_cur, insert_sql, rows, page_size=BATCH_SIZE)
        tgt_conn.commit()
        inserted += len(rows)
        logger.info(f"[{tbl}] {inserted}/{total} rows inserted...")

    # 5. Create indexes (if not exists)
    logger.info(f"[{tbl}] Creating indexes...")
    tgt_cur.execute(table_type["idx"])
    tgt_conn.commit()

    # 6. Verify
    tgt_cur.execute(f"SELECT COUNT(*) FROM {tbl}")
    tgt_count = tgt_cur.fetchone()[0]
    if tgt_count == total:
        logger.info(f"[{tbl}] OK - source={total}, target={tgt_count}")
    else:
        logger.warning(f"[{tbl}] MISMATCH - source={total}, target={tgt_count}")

    return tgt_count


def main():
    t0 = time()
    logger.info(f"Start migration: {ctime(t0)}")

    # Connect source (WIN874)
    src_cfg = get_pg_config()
    try:
        src_conn = psycopg2.connect(**src_cfg)
        src_conn.set_client_encoding('UTF8')
        src_cur = src_conn.cursor()
        logger.info(f"Source connected: {src_cfg['host']}/{src_cfg['dbname']}")
    except Exception as e:
        raise SystemExit(f"Source connection failed: {e}")

    # Connect target (UTF-8)
    tgt_cfg = get_pg_gisdata_config()
    try:
        tgt_conn = psycopg2.connect(**tgt_cfg)
        tgt_cur = tgt_conn.cursor()
        logger.info(f"Target connected: {tgt_cfg['host']}/{tgt_cfg['dbname']}")
    except Exception as e:
        raise SystemExit(f"Target connection failed: {e}")

    # Create schema on target
    logger.info("Creating schema 'pwa_dma' on target...")
    tgt_cur.execute("CREATE SCHEMA IF NOT EXISTS pwa_dma;")
    tgt_conn.commit()

    # Migrate all tables
    err_log = []
    summary = []

    for ttype in TABLE_TYPES:
        tbl = f"pwa_dma.{ttype['name']}"
        try:
            count = migrate_table(src_cur, tgt_conn, tgt_cur, ttype)
            summary.append((tbl, count))
        except Exception as e:
            tgt_conn.rollback()
            err_log.append(f"{tbl}: {e}")
            logger.error(f"[{tbl}] FAILED: {e}")

    # Close connections
    src_cur.close()
    src_conn.close()
    tgt_cur.close()
    tgt_conn.close()

    # Summary
    elapsed = time() - t0
    h = int(elapsed // 3600)
    m = int((elapsed % 3600) // 60)
    s = elapsed % 60

    logger.info("=" * 60)
    logger.info("MIGRATION SUMMARY")
    logger.info("=" * 60)
    for tbl, cnt in summary:
        logger.info(f"  {tbl}: {cnt} rows")
    logger.info(f"Total tables: {len(summary)}")
    logger.info(f"Errors: {len(err_log)}")
    logger.info(f"Elapsed: {h}h {m}m {s:.0f}s")

    if err_log:
        logger.error("Failed tables:")
        for err in err_log:
            logger.error(f"  {err}")


if __name__ == "__main__":
    main()
