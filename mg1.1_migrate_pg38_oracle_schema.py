# -*- coding: utf-8 -*-
"""
Migrate oracle schema tables from source (192.168.242.38, WIN874, PG 9.4)
to target (10.250.230.81, UTF-8, PG 16).

Tables: r1-r10 for pipe, meter, valve, firehydrant, buffer, bldg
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

logger = setup_logger('migrate_oracle_schema')

BATCH_SIZE = 5000

# ============================================================================
# DDL Templates  (use {r} placeholder for zone number)
# ============================================================================

DDL_PIPE = """
CREATE TABLE IF NOT EXISTS oracle.r{r}_pipe (
    ogc_fid SERIAL PRIMARY KEY,
    pipe_id numeric(10) NOT NULL,
    project_no varchar(150),
    old_project_no varchar(150),
    contrac_date varchar(6),
    cap_date varchar(6),
    asset_code varchar(24),
    pipe_type varchar(12),
    grade varchar(5),
    pipe_size numeric(10),
    class varchar(60),
    pipe_func numeric(10),
    laying numeric(10),
    product numeric(10),
    depth numeric(4,2),
    pipe_long numeric(30),
    yearinstall numeric(4),
    locate varchar(600),
    pipe_id_prev numeric(10),
    pwa_code varchar(21),
    rec_date varchar(18),
    password varchar(15),
    remark varchar(600),
    last_update timestamptz(6),
    hash varchar(35),
    datahash varchar(35),
    org_fid numeric(10),
    wkb_geometry geometry,
    gen_geometry geometry
);
"""

IDX_PIPE = """
CREATE INDEX IF NOT EXISTS r{r}_pipe_gengeometry_idx ON oracle.r{r}_pipe USING gist (gen_geometry);
CREATE INDEX IF NOT EXISTS r{r}_pipe_geom_gist ON oracle.r{r}_pipe USING gist (wkb_geometry);
CREATE INDEX IF NOT EXISTS r{r}_pipe_pwa_code_idx ON oracle.r{r}_pipe USING btree (pwa_code);
"""

DDL_METER = """
CREATE TABLE IF NOT EXISTS oracle.r{r}_meter (
    ogc_fid SERIAL PRIMARY KEY,
    bldg_id numeric(10) NOT NULL,
    pipe_id numeric(10),
    custcode varchar(21),
    contracno varchar(30),
    pin varchar(39),
    custitle varchar(20),
    cusname varchar(50),
    cussurname varchar(50),
    custname varchar(300),
    meterno varchar(30),
    mtrmkcode varchar(6),
    metersize varchar(6),
    bgncustdt varchar(18),
    mtrrdroute varchar(18),
    mtrseq numeric(10),
    meterstat numeric(10),
    usetype varchar(9),
    prswtusg numeric(10),
    avgwtusg numeric(10),
    bgnmtrdt varchar(18),
    addrno varchar(50),
    building varchar(200),
    floor varchar(20),
    villageno varchar(3),
    village varchar(50),
    soi varchar(30),
    road varchar(50),
    subdistrict varchar(30),
    district varchar(30),
    province varchar(30),
    zipcode varchar(5),
    custaddr varchar(600),
    custtel varchar(25),
    custstat numeric(10),
    custcode_old varchar(21),
    pwa_code varchar(21),
    password varchar(15),
    rec_date varchar(18),
    remark varchar(600),
    last_update timestamptz(6),
    hash varchar(35),
    datahash varchar(35),
    org_fid numeric(10),
    wkb_geometry geometry
);
"""

IDX_METER = """
CREATE INDEX IF NOT EXISTS r{r}_meter_wkb_geometry_geom_idx ON oracle.r{r}_meter USING gist (wkb_geometry);
"""

DDL_VALVE = """
CREATE TABLE IF NOT EXISTS oracle.r{r}_valve (
    ogc_fid SERIAL PRIMARY KEY,
    valve_id numeric(10) NOT NULL,
    valve_type numeric(10),
    valve_size numeric(10),
    valve_status numeric(10),
    depth numeric(4,2),
    round_open numeric(10),
    yearinstall varchar(12),
    drawingpath varchar(300),
    picturepath varchar(300),
    pwa_code varchar(21),
    rec_date varchar(18),
    password varchar(15),
    remark varchar(600),
    last_update timestamptz(6),
    hash varchar(35),
    datahash varchar(35),
    org_fid numeric(10),
    wkb_geometry geometry
);
"""

IDX_VALVE = """
CREATE INDEX IF NOT EXISTS r{r}_valve_wkb_geometry_geom_idx ON oracle.r{r}_valve USING gist (wkb_geometry);
"""

DDL_FIREHYDRANT = """
CREATE TABLE IF NOT EXISTS oracle.r{r}_firehydrant (
    ogc_fid SERIAL PRIMARY KEY,
    fire_id numeric(10) NOT NULL,
    fire_size numeric(10),
    fire_status numeric(10),
    pressure numeric(4,2),
    pressure_history varchar(300),
    picturepath varchar(300),
    pwa_code varchar(21),
    rec_date varchar(18),
    password varchar(15),
    remark varchar(600),
    last_update timestamptz(6),
    hash varchar(35),
    datahash varchar(35),
    org_fid numeric(10),
    wkb_geometry geometry
);
"""

IDX_FIREHYDRANT = """
CREATE INDEX IF NOT EXISTS r{r}_firehydrant_wkb_geometry_geom_idx ON oracle.r{r}_firehydrant USING gist (wkb_geometry);
"""

DDL_BUFFER = """
CREATE TABLE IF NOT EXISTS oracle.r{r}_buffer (
    pwa_code varchar NOT NULL,
    area_sqm float8,
    year varchar,
    geom geometry
);
"""

IDX_BUFFER = """
CREATE INDEX IF NOT EXISTS idx_r{r}_buffer_geom_gist ON oracle.r{r}_buffer USING gist (geom);
CREATE INDEX IF NOT EXISTS r{r}_buffer_pwa_code_idx ON oracle.r{r}_buffer USING btree (pwa_code, year);
"""

DDL_BLDG = """
CREATE TABLE IF NOT EXISTS oracle.r{r}_bldg (
    ogc_fid SERIAL PRIMARY KEY,
    bldg_id numeric(10) NOT NULL,
    housecode varchar(11),
    use_status numeric(10),
    custcode varchar(21),
    custitle varchar(20),
    cusname varchar(50),
    cussurname varchar(50),
    custname varchar(100),
    usetype varchar(2),
    addrno varchar(50),
    building varchar(200),
    floor varchar(20),
    villageno varchar(3),
    village varchar(50),
    soi varchar(30),
    road varchar(50),
    subdistrict varchar(30),
    district varchar(30),
    province varchar(30),
    zipcode varchar(5),
    custaddr varchar(200),
    custcode_old varchar(21),
    pwa_code varchar(7),
    password varchar(5),
    rec_date varchar(6),
    remark varchar(200),
    bl_type varchar(2),
    last_update timestamptz(6),
    hash varchar(35),
    datahash varchar(35),
    org_fid numeric(10),
    wkb_geometry geometry,
    buffer_radius int4
);
"""

IDX_BLDG = """
CREATE INDEX IF NOT EXISTS r{r}_bldg_wkb_geometry_geom_idx ON oracle.r{r}_bldg USING gist (wkb_geometry);
"""

# Table configs: (name, ddl_template, idx_template, columns_to_copy)
# columns_to_copy = None means SELECT * excluding ogc_fid (auto-generated on target)

TABLE_TYPES = [
    {
        "name": "pipe",
        "ddl": DDL_PIPE,
        "idx": IDX_PIPE,
        "cols": [
            "pipe_id", "project_no", "old_project_no", "contrac_date", "cap_date",
            "asset_code", "pipe_type", "grade", "pipe_size", "class",
            "pipe_func", "laying", "product", "depth", "pipe_long",
            "yearinstall", "locate", "pipe_id_prev", "pwa_code", "rec_date",
            "password", "remark", "last_update", "hash", "datahash",
            "org_fid", "wkb_geometry", "gen_geometry",
        ],
    },
    {
        "name": "meter",
        "ddl": DDL_METER,
        "idx": IDX_METER,
        "cols": [
            "bldg_id", "pipe_id", "custcode", "contracno", "pin",
            "custitle", "cusname", "cussurname", "custname", "meterno",
            "mtrmkcode", "metersize", "bgncustdt", "mtrrdroute", "mtrseq",
            "meterstat", "usetype", "prswtusg", "avgwtusg", "bgnmtrdt",
            "addrno", "building", "floor", "villageno", "village",
            "soi", "road", "subdistrict", "district", "province",
            "zipcode", "custaddr", "custtel", "custstat", "custcode_old",
            "pwa_code", "password", "rec_date", "remark", "last_update",
            "hash", "datahash", "org_fid", "wkb_geometry",
        ],
    },
    {
        "name": "valve",
        "ddl": DDL_VALVE,
        "idx": IDX_VALVE,
        "cols": [
            "valve_id", "valve_type", "valve_size", "valve_status", "depth",
            "round_open", "yearinstall", "drawingpath", "picturepath",
            "pwa_code", "rec_date", "password", "remark", "last_update",
            "hash", "datahash", "org_fid", "wkb_geometry",
        ],
    },
    {
        "name": "firehydrant",
        "ddl": DDL_FIREHYDRANT,
        "idx": IDX_FIREHYDRANT,
        "cols": [
            "fire_id", "fire_size", "fire_status", "pressure",
            "pressure_history", "picturepath",
            "pwa_code", "rec_date", "password", "remark", "last_update",
            "hash", "datahash", "org_fid", "wkb_geometry",
        ],
    },
    {
        "name": "buffer",
        "ddl": DDL_BUFFER,
        "idx": IDX_BUFFER,
        "cols": ["pwa_code", "area_sqm", "year", "geom"],
    },
    {
        "name": "bldg",
        "ddl": DDL_BLDG,
        "idx": IDX_BLDG,
        "cols": [
            "bldg_id", "housecode", "use_status", "custcode", "custitle",
            "cusname", "cussurname", "custname", "usetype", "addrno",
            "building", "floor", "villageno", "village", "soi",
            "road", "subdistrict", "district", "province", "zipcode",
            "custaddr", "custcode_old", "pwa_code", "password", "rec_date",
            "remark", "bl_type", "last_update", "hash", "datahash",
            "org_fid", "wkb_geometry", "buffer_radius",
        ],
    },
]


# ============================================================================
# Migration Logic
# ============================================================================

def migrate_table(src_cur, tgt_conn, tgt_cur, table_type, r):
    """Migrate a single table from source to target."""
    tbl = f"oracle.r{r}_{table_type['name']}"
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
    logger.info("Creating schema 'oracle' on target...")
    tgt_cur.execute("CREATE SCHEMA IF NOT EXISTS oracle;")
    tgt_conn.commit()

    # Migrate all tables
    err_log = []
    summary = []

    for ttype in TABLE_TYPES:
        for r in range(1, 11):
            tbl = f"oracle.r{r}_{ttype['name']}"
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
