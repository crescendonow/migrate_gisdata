"""
Import Collections to MongoDB 81
==================================
Duplicate ทุก collection จาก [mongodb] (192.168.246.233)
ไปยัง [mongodb_81] (10.250.230.81) โดยคงโครงสร้างและข้อมูลเดิมทั้งหมด
"""

import re
import sys
import argparse
import configparser
from pathlib import Path


def load_config():
    """โหลด configuration"""
    config = configparser.ConfigParser()
    config_path = Path(__file__).parent / 'config' / 'config.ini'

    if not config_path.exists():
        print(f"ไม่พบไฟล์ config: {config_path}")
        sys.exit(1)

    config.read(config_path, encoding='utf-8')
    return config


def clean_mongo_uri(uri):
    """ลบ parameters ที่ไม่รองรับ (เช่น 3t.* จาก Studio 3T) ออกจาก URI"""
    uri = re.sub(r'&3t\.[^&]*', '', uri)       # ลบ &3t.xxx=yyy
    uri = re.sub(r'\?3t\.[^&]*&?', '?', uri)   # ลบ ?3t.xxx=yyy ที่อยู่ต้น query
    uri = re.sub(r'[?&]$', '', uri)             # ลบ ? หรือ & ที่ค้างท้าย
    return uri


def connect_mongo(config, section):
    """เชื่อมต่อ MongoDB จาก config section ที่ระบุ"""
    from pymongo import MongoClient

    uri = clean_mongo_uri(config.get(section, 'uri').strip())
    db_name = config.get(section, 'database').strip()

    # ตรวจสอบ URI format
    if not uri.startswith(('mongodb://', 'mongodb+srv://')):
        print(f"ERROR: Invalid URI for [{section}]:")
        print(f"  URI = {uri!r}")
        print(f"  URI must begin with 'mongodb://' or 'mongodb+srv://'")
        print(f"  Please check config.ini -> [{section}] -> uri")
        sys.exit(1)

    print(f"Connecting to [{section}] database: {db_name}")
    client = MongoClient(uri, serverSelectionTimeoutMS=10000)
    client.admin.command('ping')
    print(f"[{section}] connected.")

    return client, client[db_name]


def resolve_collections(db, branch, layers=None):
    """
    ค้นหา collections จาก metadata โดยใช้ branch code และ layer names

    Args:
        db: MongoDB database instance
        branch: รหัสสาขา เช่น '5531023'
        layers: list ของ layer names เช่น ['meter', 'bldg'] หรือ None = ทุก layer

    Returns:
        list of (collection_id, alias) tuples
    """
    if layers:
        # สร้าง regex match เฉพาะ layers ที่ระบุ
        layer_pattern = '|'.join(re.escape(l) for l in layers)
        pattern = re.compile(f"^b{branch}_({layer_pattern})$")
    else:
        # match ทุก layer ในสาขา
        pattern = re.compile(f"^b{branch}_.+$")

    cursor = db['collections'].find({}, {'_id': 1, 'alias': 1})
    matched = []
    for doc in cursor:
        alias = doc.get('alias', '')
        if pattern.match(alias):
            matched.append((str(doc['_id']), alias))

    return sorted(matched, key=lambda x: x[1])


def clone_collections(source_db, target_db, batch_size=5000):
    """Clone ทุก collection จาก source ไป target"""

    # ดึงรายชื่อ collection ทั้งหมด (ข้าม system collections)
    collections = [
        name for name in source_db.list_collection_names()
        if not name.startswith('system.')
    ]

    if not collections:
        print("No collections found in source database.")
        return 0

    print(f"\nFound {len(collections)} collections to clone:")
    for name in sorted(collections):
        print(f"  - {name}")
    print()

    total_docs = 0

    for col_name in sorted(collections):
        src_col = source_db[col_name]
        tgt_col = target_db[col_name]

        doc_count = src_col.estimated_document_count()
        print(f"[{col_name}] {doc_count:,} documents")

        # Drop collection เดิมใน target ถ้ามี
        tgt_col.drop()

        # Copy indexes (ยกเว้น _id ที่สร้างอัตโนมัติ)
        indexes = src_col.list_indexes()
        index_list = []
        for idx in indexes:
            if idx['name'] == '_id_':
                continue
            keys = list(idx['key'].items())
            opts = {}
            if idx.get('unique'):
                opts['unique'] = True
            if idx.get('sparse'):
                opts['sparse'] = True
            if idx.get('name'):
                opts['name'] = idx['name']
            if idx.get('expireAfterSeconds') is not None:
                opts['expireAfterSeconds'] = idx['expireAfterSeconds']
            index_list.append((keys, opts))

        # Copy data แบบ batch
        if doc_count > 0:
            inserted = 0
            batch = []

            for doc in src_col.find():
                batch.append(doc)
                if len(batch) >= batch_size:
                    tgt_col.insert_many(batch)
                    inserted += len(batch)
                    print(f"  Inserted {inserted:,} / {doc_count:,}")
                    batch = []

            if batch:
                tgt_col.insert_many(batch)
                inserted += len(batch)

            print(f"  Inserted {inserted:,} / {doc_count:,} (done)")
            total_docs += inserted

        # สร้าง indexes หลัง insert
        for keys, opts in index_list:
            try:
                tgt_col.create_index(keys, **opts)
                print(f"  Index created: {opts.get('name', keys)}")
            except Exception as e:
                print(f"  Warning: Index '{opts.get('name', keys)}' failed: {e}")

    return total_docs


def truncate_collections(target_db, branch, layers=None):
    """
    Truncate (ลบข้อมูลทั้งหมด) จาก collections ที่ระบุบน target

    Args:
        target_db: MongoDB target database
        branch: รหัสสาขา เช่น '5531023'
        layers: list ของ layer names หรือ None = ทุก layer
    """
    matched = resolve_collections(target_db, branch, layers)

    if not matched:
        print(f"No collections found for branch={branch}, layers={layers}")
        return 0

    print(f"\nFound {len(matched)} collections to truncate:")
    for _, alias in matched:
        print(f"  - {alias}")

    # Confirmation
    confirm = input(f"\nConfirm truncate {len(matched)} collections? (y/N): ")
    if confirm.lower() != 'y':
        print("Cancelled.")
        return 0

    total_deleted = 0
    for collection_id, alias in matched:
        col = target_db[f"features_{collection_id}"]
        count_before = col.estimated_document_count()
        result = col.delete_many({})
        deleted = result.deleted_count
        total_deleted += deleted
        print(f"  [{alias}] deleted {deleted:,} documents (was {count_before:,})")

    print(f"\nTruncate completed: {total_deleted:,} total documents deleted.")
    return total_deleted


def sync_collections(source_db, target_db, branch, layers=None, batch_size=5000):
    """
    Sync (truncate + insert) ข้อมูลจาก source ไป target เฉพาะ collections ที่ระบุ

    Args:
        source_db: MongoDB source database (production)
        target_db: MongoDB target database
        branch: รหัสสาขา เช่น '5531023'
        layers: list ของ layer names หรือ None = ทุก layer
        batch_size: จำนวน documents ต่อ batch
    """
    matched = resolve_collections(source_db, branch, layers)

    if not matched:
        print(f"No collections found for branch={branch}, layers={layers}")
        return 0

    print(f"\nFound {len(matched)} collections to sync:")
    for _, alias in matched:
        print(f"  - {alias}")

    # Confirmation
    confirm = input(f"\nConfirm sync {len(matched)} collections? (target data will be replaced) (y/N): ")
    if confirm.lower() != 'y':
        print("Cancelled.")
        return 0

    print()
    total_docs = 0

    for collection_id, alias in matched:
        src_col = source_db[f"features_{collection_id}"]
        tgt_col = target_db[f"features_{collection_id}"]

        doc_count = src_col.estimated_document_count()
        print(f"[{alias}] {doc_count:,} documents in source")

        # Truncate target
        tgt_deleted = tgt_col.delete_many({}).deleted_count
        if tgt_deleted > 0:
            print(f"  Target cleared: {tgt_deleted:,} documents removed")

        # Copy indexes (ยกเว้น _id)
        index_list = []
        for idx in src_col.list_indexes():
            if idx['name'] == '_id_':
                continue
            keys = list(idx['key'].items())
            opts = {}
            if idx.get('unique'):
                opts['unique'] = True
            if idx.get('sparse'):
                opts['sparse'] = True
            if idx.get('name'):
                opts['name'] = idx['name']
            if idx.get('expireAfterSeconds') is not None:
                opts['expireAfterSeconds'] = idx['expireAfterSeconds']
            index_list.append((keys, opts))

        # Copy data แบบ batch
        if doc_count > 0:
            inserted = 0
            batch = []

            for doc in src_col.find():
                batch.append(doc)
                if len(batch) >= batch_size:
                    tgt_col.insert_many(batch)
                    inserted += len(batch)
                    print(f"  Inserted {inserted:,} / {doc_count:,}")
                    batch = []

            if batch:
                tgt_col.insert_many(batch)
                inserted += len(batch)

            print(f"  Inserted {inserted:,} / {doc_count:,} (done)")
            total_docs += inserted

        # สร้าง indexes หลัง insert
        for keys, opts in index_list:
            try:
                tgt_col.create_index(keys, **opts)
                print(f"  Index created: {opts.get('name', keys)}")
            except Exception as e:
                print(f"  Warning: Index '{opts.get('name', keys)}' failed: {e}")

    print(f"\nSync completed: {total_docs:,} total documents copied.")
    return total_docs


def main():
    parser = argparse.ArgumentParser(
        description='Import Collections: [mongodb] -> [mongodb_81]',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python import_collection_to_mongodb81.py                                         # clone ทุก collection
  python import_collection_to_mongodb81.py --action truncate --branch 5531023 --layers meter,bldg
  python import_collection_to_mongodb81.py --action sync --branch 5531023 --layers meter,bldg
  python import_collection_to_mongodb81.py --action sync --branch 5531023          # sync ทุก layer ในสาขา
        """
    )
    parser.add_argument(
        '--action', '-a',
        choices=['clone', 'truncate', 'sync'],
        default='clone',
        help='Action to perform (default: clone = clone ทุก collection)'
    )
    parser.add_argument(
        '--branch', '-b',
        help='รหัสสาขา เช่น 5531023 (required for truncate/sync)'
    )
    parser.add_argument(
        '--layers', '-l',
        help='ชั้นข้อมูล comma-separated เช่น meter,bldg (ถ้าไม่ระบุ = ทุก layer ในสาขา)'
    )

    args = parser.parse_args()

    # Validate: truncate/sync ต้องระบุ --branch
    if args.action in ('truncate', 'sync') and not args.branch:
        parser.error(f"--branch is required for --action {args.action}")

    # Parse layers
    layers = None
    if args.layers:
        layers = [l.strip() for l in args.layers.split(',') if l.strip()]

    print("=" * 55)
    print("Import Collections: [mongodb] -> [mongodb_81]")
    print(f"Action: {args.action}")
    if args.branch:
        print(f"Branch: {args.branch}")
    if layers:
        print(f"Layers: {', '.join(layers)}")
    print("=" * 55)

    config = load_config()

    if args.action == 'clone':
        # Clone ทั้งหมด (behavior เดิม)
        src_client, source_db = connect_mongo(config, 'mongodb')
        tgt_client, target_db = connect_mongo(config, 'mongodb_81')
        try:
            total = clone_collections(source_db, target_db)
            print(f"\nClone completed: {total:,} total documents copied.")
        finally:
            src_client.close()
            tgt_client.close()

    elif args.action == 'truncate':
        # Truncate เฉพาะ collections ที่ระบุ (ทำงานบน target เท่านั้น)
        tgt_client, target_db = connect_mongo(config, 'mongodb_81')
        try:
            truncate_collections(target_db, args.branch, layers)
        finally:
            tgt_client.close()

    elif args.action == 'sync':
        # Sync จาก production ไป target เฉพาะ collections ที่ระบุ
        src_client, source_db = connect_mongo(config, 'mongodb')
        tgt_client, target_db = connect_mongo(config, 'mongodb_81')
        try:
            sync_collections(source_db, target_db, args.branch, layers)
        finally:
            src_client.close()
            tgt_client.close()

    print("\nDone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
