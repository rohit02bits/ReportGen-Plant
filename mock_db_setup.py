import os
import sys
import time
import random
import yaml
import argparse
from datetime import datetime, date, timedelta
from db_client import DatabaseClient


def load_config(config_path="config.yaml"):
    """Loads configuration file if available, otherwise returns default settings."""
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f)
        except Exception as e:
            print(f"Warning: Could not read {config_path}: {e}")
    return {
        "database": {
            "fallback_to_sqlite": True,
            "sqlite_db_path": "mock_plant.db"
        },
        "columns": []
    }


def _simulate_column_value(col_def: dict, batch_no: int, timestamp_str: str):
    """Generates a realistic mock value for any configured column definition."""
    field = col_def["db_field"]
    ctype = col_def.get("type", "float")

    if field == "batch_no":
        return int(batch_no)
    if ctype == "datetime":
        return timestamp_str
    if "sim_min" in col_def and "sim_max" in col_def:
        lo, hi = float(col_def["sim_min"]), float(col_def["sim_max"])
        return int(random.uniform(lo, hi)) if ctype == "int" else round(random.uniform(lo, hi), 2)

    preset_ranges = {
        "empty_val_1": (0.0, 0.0),
        "wst_bqt_h_1": (695.0, 706.0),
        "qtz": (240.0, 280.0),
        "wst_bqt_h_2": (0.0, 0.0),
        "empty_val_2": (0.0, 0.0),
        "an_coal": (0.0, 0.0),
        "wst_bqt_h_3": (1390.0, 1415.0),
        "wst_bqt_l": (645.0, 660.0),
        "wst_fbl": (245.0, 260.0),
    }

    if field == "harfer_cok":
        return round(random.choice([
            random.uniform(280.0, 295.0),
            random.uniform(280.0, 295.0),
            random.uniform(280.0, 295.0),
            random.uniform(130.0, 150.0),
            random.uniform(400.0, 450.0),
        ]), 2)
    if field in preset_ranges:
        lo, hi = preset_ranges[field]
        return 0.00 if lo == hi else round(random.uniform(lo, hi), 2)
    if ctype == "int":
        return random.randint(10, 100)
    if ctype == "string":
        return f"BATCH_{batch_no}"
    if "empty" in field.lower():
        return 0.00
    return round(random.uniform(100.0, 500.0), 2)


def generate_batches_for_day(target_date, min_interval=8, max_interval=15, start_batch_no=1, config=None):
    """
    Generates a full day's worth of batch data (00:00:00 to 23:59:59) dynamically
    matching the columns configured in `config['columns']`.
    """
    active_cfg = config if config is not None else load_config()
    db_helper = DatabaseClient(active_cfg)
    schema_cols = db_helper.get_schema_columns()

    current_time = datetime.combine(target_date, datetime.min.time())
    end_time = datetime.combine(target_date, datetime.max.time())

    batch_no = start_batch_no
    batches = []

    while current_time < end_time:
        interval_minutes = random.randint(min_interval, max_interval)
        interval_seconds = random.randint(0, 59)
        current_time += timedelta(minutes=interval_minutes, seconds=interval_seconds)

        if current_time >= end_time:
            break

        ts_str = current_time.strftime("%Y-%m-%d %H:%M:%S")
        row_tuple = tuple(
            _simulate_column_value(col, batch_no, ts_str)
            for col in schema_cols
        )
        batches.append(row_tuple)
        batch_no += 1

    return batches


def generate_single_batch(batch_no, timestamp=None, config=None):
    """Generates a single batch dictionary dynamically matching `config['columns']`."""
    active_cfg = config if config is not None else load_config()
    db_helper = DatabaseClient(active_cfg)
    schema_cols = db_helper.get_schema_columns()

    if timestamp is None:
        timestamp = datetime.now()
    timestamp_str = timestamp.strftime("%Y-%m-%d %H:%M:%S") if isinstance(timestamp, datetime) else str(timestamp)

    return {
        col["db_field"]: _simulate_column_value(col, int(batch_no), timestamp_str)
        for col in schema_cols
    }


def setup_and_populate_db(config, target_engine="auto", days=7, specific_date=None, start_date=None, end_date=None, clear=False, drop_removed=False):
    """
    Creates/synchronizes tables and loads mock data into the configured or selected database.
    """
    db = DatabaseClient(config)

    if target_engine == "sqlite":
        db.use_sqlite = True
    elif target_engine == "sqlserver":
        db.use_sqlite = False
        db.fallback = False

    print(f"Connecting to database (Target mode: {target_engine})...")

    # 1. Initialize & Synchronize Tables
    print("1. Initializing schema and synchronizing configured columns...")
    db.init_schema(drop_removed=drop_removed)
    col_names = [c["db_field"] for c in db.get_schema_columns()]
    print(f"   ✓ Table 'batching_data' synchronized ({len(col_names)} columns: {', '.join(col_names)}).")

    # 2. Clear data if requested
    if clear:
        print("2. Clearing existing table records...")
        deleted = db.clear_data()
        print(f"   ✓ Removed {deleted} previous records.")

    # 3. Generate mock records
    print("3. Generating realistic plant batch data...")
    records = []

    today = datetime.now().date()

    if start_date and end_date:
        curr = start_date
        while curr <= end_date:
            print(f"   - Generating batches for {curr}...")
            records.extend(generate_batches_for_day(curr, config=config))
            curr += timedelta(days=1)
    else:
        for i in range(days):
            day = today - timedelta(days=i)
            print(f"   - Generating batches for past day: {day}...")
            records.extend(generate_batches_for_day(day, config=config))

        if specific_date:
            spec_dt = datetime.strptime(specific_date, "%Y-%m-%d").date() if isinstance(specific_date, str) else specific_date
            print(f"   - Generating batches for target date: {spec_dt}...")
            records.extend(generate_batches_for_day(spec_dt, config=config))
        else:
            benchmark_date = datetime.strptime("2026-05-15", "%Y-%m-%d").date()
            already_generated = any(datetime.strptime(str(r[1]), "%Y-%m-%d %H:%M:%S").date() == benchmark_date for r in records)
            if not already_generated:
                print(f"   - Generating benchmark data for {benchmark_date}...")
                records.extend(generate_batches_for_day(benchmark_date, config=config))

    # 4. Insert into DB
    print(f"4. Inserting {len(records)} mock batch records into database...")
    inserted = db.insert_batching_data_bulk(records)
    print(f"   ✓ Successfully inserted {inserted} records.")

    # 5. Verify stats
    stats = db.get_stats()
    print("\nDatabase Status Summary:")
    print(f"  • Engine: {stats.get('engine')}")
    print(f"  • Total Records: {stats.get('count')}")
    print(f"  • Earliest Timestamp: {stats.get('min_time')}")
    print(f"  • Latest Timestamp: {stats.get('max_time')}")
    print(f"  • Batch Range: {stats.get('min_batch')} -> {stats.get('max_batch')}")

    return db


def stream_mock_data(config, interval_seconds=10, target_engine="auto"):
    """
    Streams continuous live mock data batches at the specified interval.
    """
    db = DatabaseClient(config)
    if target_engine == "sqlite":
        db.use_sqlite = True
    elif target_engine == "sqlserver":
        db.use_sqlite = False
        db.fallback = False

    db.init_schema()
    stats = db.get_stats()
    next_batch_no = (stats.get("max_batch") or 0) + 1
    ts_col = db.get_timestamp_column()

    print(f"\n[Live Stream] Streaming mock batches every {interval_seconds} seconds into {stats.get('engine')}...")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            batch = generate_single_batch(next_batch_no, config=config)
            db.insert_batching_data(batch)
            preview_pairs = [
                f"{k}: {v}"
                for k, v in list(batch.items())[2:5]
            ]
            print(f"[{batch.get(ts_col)}] Inserted Batch #{batch.get('batch_no')} | " + " | ".join(preview_pairs))
            next_batch_no += 1
            time.sleep(interval_seconds)
    except KeyboardInterrupt:
        print("\n[Live Stream] Stopped live mock data streaming.")


def main():
    parser = argparse.ArgumentParser(
        description="Plant Database Schema Setup, Column Sync & Mock Data Processor",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Initialize tables and load 7 days of mock data into SQLite
  python mock_db_setup.py --sqlite

  # Synchronize DB schema with config.yaml (and drop any removed columns)
  python mock_db_setup.py --init-only --drop-removed

  # Export SQL setup & migration scripts matching config.yaml
  python mock_db_setup.py --generate-sql
"""
    )

    parser.add_argument("--config", default="config.yaml", help="Path to config.yaml (default: config.yaml)")
    parser.add_argument("--target", choices=["auto", "sqlite", "sqlserver"], default="auto", help="Database target engine (default: auto from config)")
    parser.add_argument("--sqlite", action="store_true", help="Force SQLite target database")
    parser.add_argument("--sqlserver", action="store_true", help="Force SQL Server target database")
    parser.add_argument("--days", type=int, default=7, help="Number of past days to generate data for (default: 7)")
    parser.add_argument("--date", help="Specific target date in YYYY-MM-DD format (e.g. 2026-05-15)")
    parser.add_argument("--start-date", help="Range start date in YYYY-MM-DD format")
    parser.add_argument("--end-date", help="Range end date in YYYY-MM-DD format")
    parser.add_argument("--clear", action="store_true", help="Clear existing batching_data records before populating")
    parser.add_argument("--init-only", action="store_true", help="Only create/synchronize tables and indexes without inserting mock data")
    parser.add_argument("--drop-removed", action="store_true", help="Physically drop database columns that were removed from config.yaml")
    parser.add_argument("--generate-sql", action="store_true", help="Generate SQLite & SQL Server DDL/migration scripts from config.yaml")
    parser.add_argument("--stream", action="store_true", help="Continuously insert live mock batches at intervals")
    parser.add_argument("--interval", type=int, default=10, help="Interval in seconds for live stream mode (default: 10)")
    parser.add_argument("--stats", action="store_true", help="Display current table statistics and record counts")

    args = parser.parse_args()
    config = load_config(args.config)

    target_engine = args.target
    if args.sqlite:
        target_engine = "sqlite"
    elif args.sqlserver:
        target_engine = "sqlserver"

    if args.generate_sql:
        db = DatabaseClient(config)
        tsql_path = "sample_db_migration_sqlserver.sql"
        sqlite_path = "sample_db_migration_sqlite.sql"
        with open(tsql_path, "w", encoding="utf-8") as f:
            f.write(db.generate_sql_script(dialect="sqlserver", include_sample_data=True))
        with open(sqlite_path, "w", encoding="utf-8") as f:
            f.write(db.generate_sql_script(dialect="sqlite", include_sample_data=True))
        print(f"✓ Generated SQL Server script: {tsql_path}")
        print(f"✓ Generated SQLite script:     {sqlite_path}")
        return

    if args.stats:
        db = DatabaseClient(config)
        if target_engine == "sqlite":
            db.use_sqlite = True
        elif target_engine == "sqlserver":
            db.use_sqlite = False
            db.fallback = False
        stats = db.get_stats()
        print("\nDatabase Status Summary:")
        for k, v in stats.items():
            print(f"  • {k}: {v}")
        return

    if args.init_only:
        db = DatabaseClient(config)
        if target_engine == "sqlite":
            db.use_sqlite = True
        elif target_engine == "sqlserver":
            db.use_sqlite = False
            db.fallback = False
        db.init_schema(drop_removed=args.drop_removed)
        print("✓ Tables, columns, and indexes synchronized successfully.")
        return

    if args.stream:
        stream_mock_data(config, interval_seconds=args.interval, target_engine=target_engine)
        return

    start_d = datetime.strptime(args.start_date, "%Y-%m-%d").date() if args.start_date else None
    end_d = datetime.strptime(args.end_date, "%Y-%m-%d").date() if args.end_date else None

    setup_and_populate_db(
        config=config,
        target_engine=target_engine,
        days=args.days,
        specific_date=args.date,
        start_date=start_d,
        end_date=end_d,
        clear=args.clear,
        drop_removed=args.drop_removed,
    )


if __name__ == "__main__":
    main()
