# -*- coding: utf-8 -*-
"""
Migrate giswebm_stamp schema tables from source (192.168.242.38, WIN874, PG 9.4)
to target (10.250.230.81, UTF-8, PG 16).

Tables: r1-r10 for bl_customer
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

logger = setup_logger('migrate_giswebm_stamp_to_gisdata')

BATCH_SIZE = 5000

# ============================================================================
# DDL Templates  (use {r} placeholder for zone number)
# ============================================================================

DDL_BL_CUSTOMER = """
CREATE TABLE IF NOT EXISTS giswebm_stamp.r{r}_bl_customer (
    ogc_fid SERIAL PRIMARY KEY,
    ba varchar(4),
    pwa_code varchar(7),
    custcode varchar(11),
    usetype varchar(3),
    regis_no varchar(20),
    custname varchar(200),
    custaddr varchar(200),
    custpost varchar(5),
    custtel varchar(50),
    custstat varchar(1),
    nearlocate varchar(200),
    meterno varchar(30),
    meterstat varchar(5),
    metersize varchar(5),
    mtrmkcode varchar(10),
    metermake varchar(60),
    mtrrdroute char(8),
    mtrseq numeric(10),
    bgncustdt_r date,
    bgnmtrdt_r date,
    lstmtrddt_r date,
    prsmtrcnt numeric(7),
    lstmtrcnt numeric(7),
    prswtusg numeric(7),
    avgwtusg numeric(10),
    lstwtusg1 numeric(7),
    lstwtusg2 numeric(7),
    lstwtusg3 numeric(7),
    lstwtusg4 numeric(7),
    lstwtusg5 numeric(7),
    lstwtusg6 numeric(7),
    lstwtusg7 numeric(7),
    lstwtusg8 numeric(7),
    lstwtusg9 numeric(7),
    lstwtusg10 numeric(7),
    lstwtusg11 numeric(7),
    lstwtusg12 numeric(7),
    update_date timestamp(6),
    wkb_geometry geometry,
    p_code char(6),
    a_code char(6),
    t_code char(6),
    tel char(30),
    mobile char(30),
    lstmtrddt varchar(7),
    bgncustdt varchar(18),
    bgnmtrdt varchar(18),
    is_customer varchar,
    debt_trn_status varchar,
    dma_no varchar(200),
    avg_before12 int4,
    all_wtr int4,
    all_bill int4,
    avg_before12_cis int4
);
"""

IDX_BL_CUSTOMER = """
CREATE INDEX IF NOT EXISTS idx_r{r}_bl_customer_custcode ON giswebm_stamp.r{r}_bl_customer USING btree (custcode);
CREATE INDEX IF NOT EXISTS r{r}_bl_customer_custcode_idx ON giswebm_stamp.r{r}_bl_customer USING btree (custcode);
CREATE INDEX IF NOT EXISTS r{r}_bl_customer_geometry_geom_idx ON giswebm_stamp.r{r}_bl_customer USING gist (wkb_geometry);
CREATE INDEX IF NOT EXISTS r{r}_bl_customer_pwa_code_idx ON giswebm_stamp.r{r}_bl_customer USING btree (pwa_code);
"""

# Table configs
TABLE_TYPES = [
    {
        "name": "bl_customer",
        "ddl": DDL_BL_CUSTOMER,
        "idx": IDX_BL_CUSTOMER,
        "cols": [
            "ba", "pwa_code", "custcode", "usetype", "regis_no",
            "custname", "custaddr", "custpost", "custtel", "custstat",
            "nearlocate", "meterno", "meterstat", "metersize", "mtrmkcode",
            "metermake", "mtrrdroute", "mtrseq", "bgncustdt_r", "bgnmtrdt_r",
            "lstmtrddt_r", "prsmtrcnt", "lstmtrcnt", "prswtusg", "avgwtusg",
            "lstwtusg1", "lstwtusg2", "lstwtusg3", "lstwtusg4", "lstwtusg5",
            "lstwtusg6", "lstwtusg7", "lstwtusg8", "lstwtusg9", "lstwtusg10",
            "lstwtusg11", "lstwtusg12", "update_date", "wkb_geometry",
            "p_code", "a_code", "t_code", "tel", "mobile",
            "lstmtrddt", "bgncustdt", "bgnmtrdt",
            "is_customer", "debt_trn_status", "dma_no",
            "avg_before12", "all_wtr", "all_bill", "avg_before12_cis",
        ],
    },
]


# ============================================================================
# Migration Logic
# ============================================================================

def migrate_table(src_cur, tgt_conn, tgt_cur, table_type, r):
    """Migrate a single table from source to target."""
    tbl = f"giswebm_stamp.r{r}_{table_type['name']}"
    cols = table_type["cols"]
    col_list = ", ".join(cols)

    # 1. Create table on target (if not exists)
    logger.info(f"[{tbl}] Creating table if not exists...")
    tgt_cur.execute(table_type["ddl"].format(r=r))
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
        tgt_cur.execute(table_type["idx"].format(r=r))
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
    tgt_cur.execute(table_type["idx"].format(r=r))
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
    logger.info("Creating schema 'giswebm_stamp' on target...")
    tgt_cur.execute("CREATE SCHEMA IF NOT EXISTS giswebm_stamp;")
    tgt_conn.commit()

    # Migrate all tables
    err_log = []
    summary = []

    for ttype in TABLE_TYPES:
        for r in range(1, 11):
            tbl = f"giswebm_stamp.r{r}_{ttype['name']}"
            try:
                count = migrate_table(src_cur, tgt_conn, tgt_cur, ttype, r)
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
