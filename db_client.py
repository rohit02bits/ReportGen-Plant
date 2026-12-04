import os
import re
import sys
import logging
import sqlite3
import pandas as pd
from datetime import datetime

# Setup logger
logger = logging.getLogger("ReportGenerator.DbClient")

# Default fallback columns if config["columns"] is empty or omitted
DEFAULT_COLUMNS = [
    {"excel_col": "B", "db_field": "batch_no", "excel_header": "BATCH NO.", "type": "int", "format": "0"},
    {"excel_col": "D", "db_field": "batching_time", "excel_header": "BATCHING TIME", "type": "datetime", "format": "DD-MM-YY-HH:MM:SS"},
    {"excel_col": "F", "db_field": "empty_val_1", "excel_header": "EMPTY", "type": "float", "format": "0.00", "avg_summary": True},
    {"excel_col": "H", "db_field": "wst_bqt_h_1", "excel_header": "WST BQT H", "type": "float", "format": "0.00", "avg_summary": True},
    {"excel_col": "J", "db_field": "qtz", "excel_header": "QTZ", "type": "float", "format": "0.00", "avg_summary": True},
    {"excel_col": "L", "db_field": "wst_bqt_h_2", "excel_header": "WST BQT H", "type": "float", "format": "0.00", "avg_summary": True},
    {"excel_col": "N", "db_field": "empty_val_2", "excel_header": "EMPTY", "type": "float", "format": "0.00", "avg_summary": True},
    {"excel_col": "P", "db_field": "an_coal", "excel_header": "AN COAL", "type": "float", "format": "0.00", "avg_summary": True},
    {"excel_col": "R", "db_field": "wst_bqt_h_3", "excel_header": "WST BQT H", "type": "float", "format": "0.00", "avg_summary": True},
    {"excel_col": "T", "db_field": "harfer_cok", "excel_header": "HARFER COK", "type": "float", "format": "0.00", "avg_summary": True},
    {"excel_col": "V", "db_field": "wst_bqt_l", "excel_header": "WST BQT L", "type": "float", "format": "0.00", "avg_summary": True},
    {"excel_col": "X", "db_field": "wst_fbl", "excel_header": "WST FBL", "type": "float", "format": "0.00", "avg_summary": True},
]

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def validate_sql_identifier(name: str) -> str:
    """Validates a SQL column/table identifier to prevent malformed DDL or SQL injection."""
    clean = str(name or "").strip()
    if not _IDENTIFIER_RE.match(clean):
        raise ValueError(
            f"Invalid database column identifier '{name}'. "
            "Column db_field names must start with a letter or underscore and contain only letters, digits, and underscores."
        )
    return clean


def get_configured_columns(config: dict) -> list:
    """
    Returns deduplicated, validated column metadata definitions from config['columns'].
    Ensures core tracking columns (batch_no and batching_time/datetime) are present for DB operations,
    while preserving exact user-configured column ordering.
    """
    raw_cols = config.get("columns") if isinstance(config, dict) else None
    if not raw_cols:
        raw_cols = DEFAULT_COLUMNS

    normalized = []
    seen_fields = set()
    for col in raw_cols:
        if not isinstance(col, dict) or not col.get("db_field"):
            continue
        field = validate_sql_identifier(col["db_field"])
        if field in seen_fields:
            continue
        seen_fields.add(field)
        entry = dict(col)
        entry["db_field"] = field
        entry["type"] = str(col.get("type", "float")).strip().lower()
        normalized.append(entry)

    return normalized


class DatabaseClient:
    def __init__(self, config):
        self.config = config or {}
        self.db_config = self.config.get("database", {})
        self.fallback = self.db_config.get("fallback_to_sqlite", True)
        self.auto_sync_columns = self.db_config.get("auto_sync_columns", True)
        self.auto_drop_removed_columns = self.db_config.get("auto_drop_removed_columns", False)

        sqlite_raw = str(self.db_config.get("sqlite_db_path", "mock_plant.db") or "mock_plant.db").strip()
        # Repair unescaped Windows backslashes in double-quoted YAML strings (e.g. "\P" -> U+2029, "\L" -> U+2028, "\N" -> U+0085)
        sqlite_raw = (
            sqlite_raw.replace("\u2029", "\\P")
            .replace("\u2028", "\\L")
            .replace("\u0085", "\\N")
        )
        for ch in ("\ufeff", "\u200b", "\r", "\n", "\t"):
            sqlite_raw = sqlite_raw.replace(ch, "")
        if not os.path.isabs(sqlite_raw):
            base_dir = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
            self.sqlite_path = os.path.join(base_dir, sqlite_raw)
        else:
            self.sqlite_path = sqlite_raw
        engine = str(self.db_config.get("engine", "")).strip().lower()
        driver = str(self.db_config.get("driver", "")).strip().lower()
        self.use_sqlite = (engine == "sqlite" or "sqlite" in driver)
        self._sqlserver_synced = False

    # =========================================================================
    # Dynamic Column & Schema Helpers
    # =========================================================================

    def get_schema_columns(self) -> list:
        """
        Returns the full list of database column definitions required by the current config.
        Always includes `batch_no` (int) and a timestamp column (`batching_time` or configured datetime column)
        so shift time-window queries and batch tracking continue working even if hidden from the Excel report,
        followed by all user-configured columns in `config['columns']`.
        """
        report_cols = get_configured_columns(self.config)
        by_name = {c["db_field"]: c for c in report_cols}

        timestamp_col = self.get_timestamp_column()
        schema_cols = []

        if "batch_no" in by_name:
            schema_cols.append(by_name["batch_no"])
        else:
            schema_cols.append({"db_field": "batch_no", "type": "int", "excel_header": "BATCH NO."})

        if timestamp_col in by_name:
            if timestamp_col != "batch_no":
                schema_cols.append(by_name[timestamp_col])
        else:
            schema_cols.append({"db_field": timestamp_col, "type": "datetime", "excel_header": "BATCHING TIME"})

        added = {c["db_field"] for c in schema_cols}
        for c in report_cols:
            if c["db_field"] not in added:
                schema_cols.append(c)
                added.add(c["db_field"])

        return schema_cols

    def get_report_columns(self) -> list:
        """Returns strictly the columns configured under `config['columns']` in order."""
        return get_configured_columns(self.config)

    def get_timestamp_column(self) -> str:
        """Returns the configured datetime column name (defaults to 'batching_time')."""
        for col in get_configured_columns(self.config):
            if col.get("type") == "datetime":
                return col["db_field"]
        return "batching_time"

    @staticmethod
    def _sqlite_col_type_def(col: dict) -> str:
        col_type = col.get("type", "float")
        field = col["db_field"]
        if field == "batch_no":
            return "INTEGER NOT NULL DEFAULT 0"
        if col_type == "int":
            return "INTEGER DEFAULT 0"
        if col_type == "datetime":
            return "TEXT NOT NULL DEFAULT ''"
        if col_type == "string":
            return "TEXT DEFAULT ''"
        return "REAL DEFAULT 0.00"

    @staticmethod
    def _sqlserver_col_type_def(col: dict, for_alter: bool = False) -> str:
        col_type = col.get("type", "float")
        field = col["db_field"]
        if field == "batch_no" and not for_alter:
            return "[int] NOT NULL"
        if col_type == "int":
            return "[int] NULL DEFAULT 0"
        if col_type == "datetime":
            return "[datetime] NOT NULL DEFAULT GETDATE()" if for_alter else "[datetime] NOT NULL"
        if col_type == "string":
            return "[nvarchar](255) NULL DEFAULT N''"
        return "[decimal](18, 2) NULL DEFAULT 0.00"

    # =========================================================================
    # Connection Management
    # =========================================================================

    def _detect_odbc_driver(self):
        """Auto-detects available SQL Server ODBC driver if preferred driver is not installed."""
        preferred = self.db_config.get("driver", "ODBC Driver 17 for SQL Server")
        try:
            import pyodbc
            available = pyodbc.drivers()
            if preferred in available:
                return preferred
            for alt in ["ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "ODBC Driver 13 for SQL Server", "SQL Server Native Client 11.0", "SQL Server"]:
                if alt in available:
                    logger.info(f"Preferred ODBC driver '{preferred}' not found. Auto-detected available driver: '{alt}'")
                    return alt
        except Exception:
            pass
        return preferred

    def _build_conn_str(self, server):
        raw_conn_str = self.db_config.get("connection_string")
        if raw_conn_str:
            return raw_conn_str
            
        driver = self._detect_odbc_driver()
        database = self.db_config.get("database", "PlantDB")
        trusted = self.db_config.get("trusted_connection", False)
        username = self.db_config.get("username", "")
        password = self.db_config.get("password", "")
        
        # Include TrustServerCertificate=yes and Encrypt=no to work seamlessly with both Driver 17 and Driver 18
        extra_flags = "TrustServerCertificate=yes;Encrypt=no;Connection Timeout=4;"
        
        if trusted:
            return f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};Trusted_Connection=yes;{extra_flags}"
        else:
            return f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};UID={username};PWD={password};{extra_flags}"

    def _get_connection_string(self):
        server = self.db_config.get("server", "localhost")
        return self._build_conn_str(server)

    def _connect_sql_server(self):
        import pyodbc
        
        raw_conn_str = self.db_config.get("connection_string")
        if raw_conn_str:
            logger.info("Connecting to SQL Server using explicit connection_string from config.")
            conn = pyodbc.connect(raw_conn_str, timeout=4)
            if self.auto_sync_columns and not self._sqlserver_synced:
                self._sync_sqlserver_columns_on_conn(conn, drop_removed=self.auto_drop_removed_columns)
                self._sqlserver_synced = True
            return conn

        primary_server = self.db_config.get("server", "localhost")
        logger.info(f"Connecting to SQL Server: SERVER={primary_server}, DATABASE={self.db_config.get('database')}")
        
        # List of server name variations to try if primary fails with 08001 (instance not found)
        candidates = [primary_server]
        if "\\" in primary_server:
            inst_name = primary_server.split("\\", 1)[1]
            candidates.extend([
                f".\\{inst_name}",
                f"(local)\\{inst_name}",
                f"127.0.0.1\\{inst_name}",
                f"np:\\\\.\\pipe\\MSSQL${inst_name}\\sql\\query",
                f"np:{primary_server}",
                ".",
                "localhost",
                "(local)"
            ])
        elif primary_server.lower() in ["localhost", "127.0.0.1", ".", "(local)"]:
            candidates.extend([".", "(local)", "localhost", "127.0.0.1", "np:\\\\.\\pipe\\sql\\query"])

        last_error = None
        for candidate in dict.fromkeys(candidates):
            conn_str = self._build_conn_str(candidate)
            try:
                logger.debug(f"Attempting SQL Server connection with SERVER={candidate}...")
                conn = pyodbc.connect(conn_str, timeout=4)
                if candidate != primary_server:
                    logger.info(f"Successfully connected to SQL Server using alternate server name: '{candidate}'")
                if self.auto_sync_columns and not self._sqlserver_synced:
                    self._sync_sqlserver_columns_on_conn(conn, drop_removed=self.auto_drop_removed_columns)
                    self._sqlserver_synced = True
                return conn
            except Exception as e:
                last_error = e
                logger.debug(f"Failed connecting to SQL Server with SERVER={candidate}: {e}")

        logger.error(
            f"Failed to connect to SQL Server after trying server variations: {candidates}. "
            "Please verify: 1) SQL Server (SQLEXPRESS) service is running ('net start MSSQL$SQLEXPRESS'), "
            "2) SQL Server Browser service is running ('net start SQLBrowser'), "
            "3) TCP/IP and Named Pipes are enabled in SQL Server Configuration Manager."
        )
        raise last_error

    def _connect_sqlite(self):
        logger.info(f"Connecting to SQLite database: {self.sqlite_path}")
        sqlite_dir = os.path.dirname(os.path.abspath(self.sqlite_path))
        if sqlite_dir and not os.path.exists(sqlite_dir):
            os.makedirs(sqlite_dir, exist_ok=True)
            
        conn = sqlite3.connect(self.sqlite_path)
        self._ensure_sqlite_schema_on_conn(conn, drop_removed=self.auto_drop_removed_columns)
        return conn

    def _ensure_sqlite_schema_on_conn(self, conn, drop_removed: bool = False):
        """Creates `batching_data` if missing and syncs added (and optionally removed) columns."""
        schema_cols = self.get_schema_columns()
        ts_col = self.get_timestamp_column()
        col_defs_sql = ",\n            ".join(
            f"{c['db_field']} {self._sqlite_col_type_def(c)}" for c in schema_cols
        )

        cursor = conn.cursor()
        cursor.execute(f"CREATE TABLE IF NOT EXISTS batching_data (\n            {col_defs_sql}\n        );")
        cursor.execute(f"CREATE INDEX IF NOT EXISTS IX_batching_data_batching_time ON batching_data ({ts_col} ASC);")

        if self.auto_sync_columns or drop_removed:
            cursor.execute("PRAGMA table_info(batching_data);")
            existing_cols = [row[1] for row in cursor.fetchall()]
            existing_lower = {c.lower(): c for c in existing_cols}
            desired_lower = {c["db_field"].lower(): c for c in schema_cols}

            # Add any newly configured columns missing from existing table
            for col in schema_cols:
                fname = col["db_field"]
                if fname.lower() not in existing_lower:
                    col_def = self._sqlite_col_type_def(col)
                    logger.info(f"Adding new configured column '{fname}' ({col_def}) to SQLite batching_data table.")
                    cursor.execute(f"ALTER TABLE batching_data ADD COLUMN {fname} {col_def};")

            # Optionally drop columns removed from config.yaml
            if drop_removed:
                protected = {"batch_no", ts_col.lower()}
                for exist_col in existing_cols:
                    if exist_col.lower() not in desired_lower and exist_col.lower() not in protected:
                        try:
                            logger.info(f"Dropping removed column '{exist_col}' from SQLite batching_data table.")
                            cursor.execute(f"ALTER TABLE batching_data DROP COLUMN {exist_col};")
                        except sqlite3.OperationalError as drop_err:
                            logger.warning(f"SQLite version does not support DROP COLUMN for '{exist_col}': {drop_err}")

        conn.commit()

    def _sync_sqlserver_columns_on_conn(self, conn, drop_removed: bool = False):
        """Syncs added (and optionally removed) columns on an existing SQL Server `[dbo].[batching_data]` table."""
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'batching_data'"
        )
        rows = cursor.fetchall()
        if not rows:
            # Table does not exist yet; init_schema() will create it when invoked
            return

        existing_cols = [r[0] for r in rows]
        existing_lower = {c.lower(): c for c in existing_cols}
        schema_cols = self.get_schema_columns()
        desired_lower = {c["db_field"].lower(): c for c in schema_cols}
        ts_col = self.get_timestamp_column()

        changed = False
        for col in schema_cols:
            fname = col["db_field"]
            if fname.lower() not in existing_lower:
                sql_type = self._sqlserver_col_type_def(col, for_alter=True)
                logger.info(f"Adding new configured column '[{fname}]' ({sql_type}) to SQL Server [dbo].[batching_data].")
                cursor.execute(f"ALTER TABLE [dbo].[batching_data] ADD [{fname}] {sql_type};")
                changed = True

        if drop_removed:
            protected = {"batch_no", ts_col.lower()}
            cols_to_drop = [
                c for c in existing_cols
                if c.lower() not in desired_lower and c.lower() not in protected
            ]
            if cols_to_drop:
                # Drop non-clustered index first if it includes columns being dropped
                cursor.execute("""
                IF EXISTS (SELECT * FROM sys.indexes WHERE name = N'IX_batching_data_batching_time' AND object_id = OBJECT_ID(N'[dbo].[batching_data]'))
                    DROP INDEX [IX_batching_data_batching_time] ON [dbo].[batching_data];
                """)
                for col_name in cols_to_drop:
                    validate_sql_identifier(col_name)
                    logger.info(f"Dropping removed column '[{col_name}]' from SQL Server [dbo].[batching_data].")
                    # Drop default constraint on the column if one exists
                    cursor.execute(f"""
                    DECLARE @ConstraintName nvarchar(200);
                    SELECT @ConstraintName = dc.name
                    FROM sys.default_constraints dc
                    INNER JOIN sys.columns c ON dc.parent_object_id = c.object_id AND dc.parent_column_id = c.column_id
                    WHERE dc.parent_object_id = OBJECT_ID(N'[dbo].[batching_data]') AND c.name = N'{col_name}';
                    IF @ConstraintName IS NOT NULL
                        EXEC('ALTER TABLE [dbo].[batching_data] DROP CONSTRAINT [' + @ConstraintName + ']');
                    ALTER TABLE [dbo].[batching_data] DROP COLUMN [{col_name}];
                    """)
                    changed = True

                # Recreate covering index with current columns
                include_cols = [c["db_field"] for c in schema_cols if c["db_field"].lower() != ts_col.lower()]
                include_clause = f" INCLUDE ({', '.join(f'[{c}]' for c in include_cols)})" if include_cols else ""
                cursor.execute(
                    f"CREATE NONCLUSTERED INDEX [IX_batching_data_batching_time] "
                    f"ON [dbo].[batching_data] ([{ts_col}] ASC){include_clause};"
                )

        if changed:
            conn.commit()

    def _format_db_error(self, e):
        """Converts raw database exceptions into crisp, actionable error messages."""
        err_str = str(e)
        server = self.db_config.get("server", "localhost")
        database = self.db_config.get("database", "PlantDB")
        driver = self.db_config.get("driver", "ODBC Driver 17 for SQL Server")

        if "08001" in err_str or "Error Locating Server/Instance" in err_str:
            return (
                f"Instance '{server}' is unreachable [ODBC 08001]. "
                "Ensure SQL Server service ('net start MSSQL$SQLEXPRESS') and SQL Server Browser service ('net start SQLBrowser') are running."
            )
        elif "4060" in err_str or "Cannot open database" in err_str:
            return (
                f"Database '{database}' does not exist on '{server}' [ODBC 4060]. "
                "Run schema_sqlserver.sql in SSMS or 'python mock_db_setup.py --sqlserver --init-only' to create it."
            )
        elif "18456" in err_str or "28000" in err_str or "Login failed" in err_str:
            user = self.db_config.get("username") or "Windows User"
            return (
                f"Authentication failed for user '{user}' [ODBC 18456]. "
                "Check password or set trusted_connection: true for Windows Authentication."
            )
        elif "IM002" in err_str or ("driver" in err_str.lower() and "not found" in err_str.lower()):
            return (
                f"ODBC driver '{driver}' not found [ODBC IM002]. "
                "Please install Microsoft ODBC Driver 17 or 18 for SQL Server."
            )
        elif "No module named 'pyodbc'" in err_str:
            return "Missing 'pyodbc' package. Install with 'pip install pyodbc' or set engine: 'sqlite' in config.yaml."

        if isinstance(e, tuple) and len(e) >= 2:
            return f"{e[0]}: {str(e[1]).split('] ')[-1]}"
        return err_str

    def get_connection(self):
        """
        Returns an active database connection (SQL Server or SQLite).
        Sets self.use_sqlite = True if falling back to SQLite.
        """
        if self.use_sqlite:
            return self._connect_sqlite()
        try:
            return self._connect_sql_server()
        except Exception as e:
            crisp_error = self._format_db_error(e)
            if self.fallback:
                logger.warning(f"SQL Server connection failed: {crisp_error} Falling back to SQLite.")
                self.use_sqlite = True
                return self._connect_sqlite()
            logger.error(f"SQL Server connection failed: {crisp_error}")
            raise e

    def init_schema(self, drop_removed: bool = False):
        """
        Initializes and synchronizes the `batching_data` table and index to match `config.yaml`.
        Adds any newly configured columns automatically, and drops removed columns if `drop_removed=True`.
        Works with both SQL Server and SQLite.
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        schema_cols = self.get_schema_columns()
        ts_col = self.get_timestamp_column()
        try:
            if self.use_sqlite:
                logger.info("Ensuring SQLite schema and configured columns are synchronized...")
                self._ensure_sqlite_schema_on_conn(conn, drop_removed=drop_removed)
            else:
                logger.info("Ensuring SQL Server schema and configured columns are synchronized...")
                col_defs_sql = ",\n                        ".join(
                    f"[{c['db_field']}] {self._sqlserver_col_type_def(c, for_alter=False)}"
                    for c in schema_cols
                )
                cursor.execute(f"""
                IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[batching_data]') AND type in (N'U'))
                BEGIN
                    CREATE TABLE [dbo].[batching_data](
                        {col_defs_sql}
                    ) ON [PRIMARY]
                END
                """)
                conn.commit()

                # Sync any added or removed columns on existing table
                self._sync_sqlserver_columns_on_conn(conn, drop_removed=drop_removed)

                include_cols = [c["db_field"] for c in schema_cols if c["db_field"].lower() != ts_col.lower()]
                include_clause = f"\n                    INCLUDE ({', '.join(f'[{c}]' for c in include_cols)})" if include_cols else ""
                cursor.execute(f"""
                IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name = N'IX_batching_data_batching_time' AND object_id = OBJECT_ID(N'[dbo].[batching_data]'))
                BEGIN
                    CREATE NONCLUSTERED INDEX [IX_batching_data_batching_time] 
                    ON [dbo].[batching_data] ([{ts_col}] ASC){include_clause}
                END
                """)
                conn.commit()
            logger.info("Database schema initialized and synchronized successfully.")
            return True
        except Exception as e:
            logger.error(f"Failed to initialize database schema: {e}", exc_info=True)
            raise e
        finally:
            conn.close()

    # =========================================================================
    # SQL Script Generation (SQL Server & SQLite)
    # =========================================================================

    def generate_sql_script(self, dialect: str = "sqlserver", removed_columns: list = None, include_sample_data: bool = True) -> str:
        """
        Generates a ready-to-run SQL setup & migration script (`CREATE TABLE`, idempotent `ALTER TABLE`
        to add/drop columns, index creation, and sample `INSERT` rows) matching `config['columns']`.
        """
        dialect = str(dialect or "sqlserver").strip().lower()
        schema_cols = self.get_schema_columns()
        ts_col = self.get_timestamp_column()
        removed_columns = [validate_sql_identifier(c) for c in (removed_columns or [])]

        if dialect == "sqlite":
            return self._generate_sqlite_script(schema_cols, ts_col, removed_columns, include_sample_data)
        return self._generate_sqlserver_script(schema_cols, ts_col, removed_columns, include_sample_data)

    def _sample_value_for_col(self, col: dict, row_idx: int) -> str:
        field = col["db_field"]
        ctype = col.get("type", "float")
        if field == "batch_no":
            return str(row_idx)
        if ctype == "datetime":
            minute = 9 + (row_idx - 1) * 8
            return f"'2026-05-15 06:{minute:02d}:30'"
        if ctype == "int":
            return str(10 * row_idx)
        if ctype == "string":
            return f"'BATCH_{row_idx}'"
        # Realistic sample values for known or custom float columns
        presets = {
            "empty_val_1": 0.00,
            "wst_bqt_h_1": 700.50 + row_idx,
            "qtz": 250.25 + row_idx,
            "wst_bqt_h_2": 0.00,
            "empty_val_2": 0.00,
            "an_coal": 0.00,
            "wst_bqt_h_3": 1400.10 + row_idx,
            "harfer_cok": 290.40 + row_idx,
            "wst_bqt_l": 650.15 + row_idx,
            "wst_fbl": 250.30 + row_idx,
        }
        val = presets.get(field, 100.00 + row_idx * 2.5)
        return f"{val:.2f}"

    def _generate_sqlserver_script(self, schema_cols: list, ts_col: str, removed_columns: list, include_sample_data: bool) -> str:
        db_name = self.db_config.get("database", "PlantDB")
        col_defs = ",\n        ".join(
            f"[{c['db_field']}] {self._sqlserver_col_type_def(c, for_alter=False)}"
            for c in schema_cols
        )
        include_cols = [c["db_field"] for c in schema_cols if c["db_field"].lower() != ts_col.lower()]
        include_clause = f"\n    INCLUDE ({', '.join(f'[{c}]' for c in include_cols)})" if include_cols else ""

        lines = [
            "-- ============================================================================",
            "-- SQL Server (T-SQL) Dynamic Schema & Migration Script for Plant Batching Report",
            f"-- Generated from config.yaml | Target Database: [{db_name}]",
            "-- ============================================================================",
            f"-- USE [{db_name}];",
            "-- GO",
            "",
            "-- 1. Create table [dbo].[batching_data] if it does not exist",
            "IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[batching_data]') AND type in (N'U'))",
            "BEGIN",
            "    CREATE TABLE [dbo].[batching_data](",
            f"        {col_defs}",
            "    ) ON [PRIMARY];",
            "END",
            "GO",
            "",
            "-- 2. Add any newly configured columns from config.yaml (Idempotent / Safe on existing data)",
        ]

        for c in schema_cols:
            fname = c["db_field"]
            if fname in ("batch_no", ts_col):
                continue
            alter_def = self._sqlserver_col_type_def(c, for_alter=True)
            lines.extend([
                f"IF COL_LENGTH('dbo.batching_data', '{fname}') IS NULL",
                "BEGIN",
                f"    ALTER TABLE [dbo].[batching_data] ADD [{fname}] {alter_def};",
                f"    PRINT 'Added column [{fname}] to [dbo].[batching_data]';",
                "END",
            ])
        lines.append("GO")
        lines.append("")

        lines.append("-- 3. (Optional) Drop columns that were removed from config.yaml")
        if removed_columns:
            lines.append("IF EXISTS (SELECT * FROM sys.indexes WHERE name = N'IX_batching_data_batching_time' AND object_id = OBJECT_ID(N'[dbo].[batching_data]'))")
            lines.append("    DROP INDEX [IX_batching_data_batching_time] ON [dbo].[batching_data];")
            lines.append("GO")
            for rem in removed_columns:
                lines.extend([
                    f"IF COL_LENGTH('dbo.batching_data', '{rem}') IS NOT NULL",
                    "BEGIN",
                    "    DECLARE @ConstraintName nvarchar(200);",
                    "    SELECT @ConstraintName = dc.name",
                    "    FROM sys.default_constraints dc",
                    "    INNER JOIN sys.columns c ON dc.parent_object_id = c.object_id AND dc.parent_column_id = c.column_id",
                    f"    WHERE dc.parent_object_id = OBJECT_ID(N'[dbo].[batching_data]') AND c.name = N'{rem}';",
                    "    IF @ConstraintName IS NOT NULL",
                    "        EXEC('ALTER TABLE [dbo].[batching_data] DROP CONSTRAINT [' + @ConstraintName + ']');",
                    f"    ALTER TABLE [dbo].[batching_data] DROP COLUMN [{rem}];",
                    f"    PRINT 'Dropped removed column [{rem}] from [dbo].[batching_data]';",
                    "END",
                    "GO",
                ])
        else:
            lines.extend([
                "-- Example template to drop a deleted column (replace 'old_column_name' and uncomment):",
                "/*",
                "IF EXISTS (SELECT * FROM sys.indexes WHERE name = N'IX_batching_data_batching_time' AND object_id = OBJECT_ID(N'[dbo].[batching_data]'))",
                "    DROP INDEX [IX_batching_data_batching_time] ON [dbo].[batching_data];",
                "IF COL_LENGTH('dbo.batching_data', 'old_column_name') IS NOT NULL",
                "BEGIN",
                "    DECLARE @df nvarchar(200);",
                "    SELECT @df = dc.name FROM sys.default_constraints dc",
                "    INNER JOIN sys.columns c ON dc.parent_object_id = c.object_id AND dc.parent_column_id = c.column_id",
                "    WHERE dc.parent_object_id = OBJECT_ID(N'[dbo].[batching_data]') AND c.name = N'old_column_name';",
                "    IF @df IS NOT NULL EXEC('ALTER TABLE [dbo].[batching_data] DROP CONSTRAINT [' + @df + ']');",
                "    ALTER TABLE [dbo].[batching_data] DROP COLUMN [old_column_name];",
                "END",
                "*/",
            ])
        lines.append("")

        lines.extend([
            "-- 4. Rebuild / Ensure Covering Index matches current configured columns",
            "IF EXISTS (SELECT * FROM sys.indexes WHERE name = N'IX_batching_data_batching_time' AND object_id = OBJECT_ID(N'[dbo].[batching_data]'))",
            "    DROP INDEX [IX_batching_data_batching_time] ON [dbo].[batching_data];",
            "GO",
            "CREATE NONCLUSTERED INDEX [IX_batching_data_batching_time]",
            f"    ON [dbo].[batching_data] ([{ts_col}] ASC){include_clause};",
            "GO",
        ])

        if include_sample_data:
            col_names_bracketed = ", ".join(f"[{c['db_field']}]" for c in schema_cols)
            value_rows = []
            for r_idx in range(1, 6):
                vals = ", ".join(self._sample_value_for_col(c, r_idx) for c in schema_cols)
                value_rows.append(f"    ({vals})")
            lines.extend([
                "",
                "-- 5. Insert Sample Verification Records",
                f"DELETE FROM [dbo].[batching_data] WHERE [{ts_col}] >= '2026-05-15 06:00:00' AND [{ts_col}] < '2026-05-15 07:00:00';",
                "GO",
                f"INSERT INTO [dbo].[batching_data] ({col_names_bracketed})",
                "VALUES",
                ",\n".join(value_rows) + ";",
                "GO",
                "",
                "SELECT TOP 10 * FROM [dbo].[batching_data] ORDER BY [" + ts_col + "] DESC;",
                "GO",
            ])

        return "\n".join(lines) + "\n"

    def _generate_sqlite_script(self, schema_cols: list, ts_col: str, removed_columns: list, include_sample_data: bool) -> str:
        col_defs = ",\n    ".join(
            f"{c['db_field']} {self._sqlite_col_type_def(c)}"
            for c in schema_cols
        )
        lines = [
            "-- ============================================================================",
            "-- SQLite Dynamic Schema & Migration Script for Plant Batching Report",
            "-- Generated from config.yaml | Usage: sqlite3 mock_plant.db < schema_sqlite_generated.sql",
            "-- ============================================================================",
            "",
            "-- 1. Create table batching_data if it does not exist",
            "CREATE TABLE IF NOT EXISTS batching_data (",
            f"    {col_defs}",
            ");",
            "",
            "-- 2. Create index on timestamp column for fast shift window queries",
            f"CREATE INDEX IF NOT EXISTS IX_batching_data_batching_time ON batching_data ({ts_col} ASC);",
            "",
            "-- 3. (Optional) ALTER TABLE statements when modifying an existing SQLite database:",
            "--    Uncomment any ADD COLUMN or DROP COLUMN statement needed (SQLite 3.35+):",
        ]
        for c in schema_cols:
            fname = c["db_field"]
            if fname in ("batch_no", ts_col):
                continue
            lines.append(f"-- ALTER TABLE batching_data ADD COLUMN {fname} {self._sqlite_col_type_def(c)};")

        if removed_columns:
            for rem in removed_columns:
                lines.append(f"ALTER TABLE batching_data DROP COLUMN {rem};")
        else:
            lines.append("-- ALTER TABLE batching_data DROP COLUMN old_column_name;")

        if include_sample_data:
            col_names = ", ".join(c["db_field"] for c in schema_cols)
            value_rows = []
            for r_idx in range(1, 6):
                vals = ", ".join(self._sample_value_for_col(c, r_idx) for c in schema_cols)
                value_rows.append(f"    ({vals})")
            lines.extend([
                "",
                "-- 4. Insert Sample Verification Records",
                "BEGIN TRANSACTION;",
                f"DELETE FROM batching_data WHERE {ts_col} >= '2026-05-15 06:00:00' AND {ts_col} < '2026-05-15 07:00:00';",
                f"INSERT INTO batching_data ({col_names})",
                "VALUES",
                ",\n".join(value_rows) + ";",
                "COMMIT;",
                "",
                f"SELECT 'Total records in batching_data: ' || COUNT(*) AS status FROM batching_data;",
            ])

        return "\n".join(lines) + "\n"

    # =========================================================================
    # Data Querying & Insertion (Fully Dynamic)
    # =========================================================================

    def get_batching_data(self, start_dt: datetime, end_dt: datetime):
        """
        Queries the database for batching data between start_dt (inclusive) and end_dt (exclusive).
        Dynamically selects only the columns currently configured in `config['columns']`.
        Returns a pandas DataFrame.
        """
        report_cols = self.get_report_columns()
        db_fields = [c["db_field"] for c in report_cols]

        if not db_fields:
            logger.error("No columns mapped in configuration columns list!")
            return pd.DataFrame()

        timestamp_col = self.get_timestamp_column()
        conn = None
        try:
            conn = self.get_connection()
            if self.use_sqlite:
                fields_str = ", ".join(db_fields)
                table_name = "batching_data"
            else:
                fields_str = ", ".join(f"[{f}]" for f in db_fields)
                table_name = "[dbo].[batching_data]"

            ts_expr = timestamp_col if self.use_sqlite else f"[{timestamp_col}]"
            query = (
                f"SELECT {fields_str} FROM {table_name} "
                f"WHERE {ts_expr} >= ? AND {ts_expr} < ? "
                f"ORDER BY {ts_expr} ASC"
            )

            logger.info(f"Querying data from {start_dt} to {end_dt}")
            logger.debug(f"SQL: {query}")

            df = pd.read_sql_query(
                query,
                conn,
                params=(start_dt.strftime('%Y-%m-%d %H:%M:%S'), end_dt.strftime('%Y-%m-%d %H:%M:%S'))
            )
            logger.info(f"Successfully retrieved {len(df)} records from the database.")
            return df
        except Exception as e:
            logger.error(f"Error querying database: {e}", exc_info=True)
            raise e
        finally:
            if conn:
                conn.close()
                logger.debug("Database connection closed.")

    def _coerce_value(self, col_def: dict, val):
        """Coerces a raw value into the SQL-compatible Python type for `col_def`."""
        field = col_def["db_field"]
        ctype = col_def.get("type", "float")
        if field == "batch_no":
            return int(float(val)) if val is not None else 1
        if ctype == "datetime":
            if val is None or val == "":
                return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            if isinstance(val, datetime):
                return val.strftime('%Y-%m-%d %H:%M:%S')
            return str(val)
        if ctype == "int":
            return int(float(val)) if val is not None else 0
        if ctype == "string":
            return str(val) if val is not None else ""
        return float(val) if val is not None else 0.0

    def insert_batching_data(self, data_dict: dict):
        """
        Inserts a single batching record into SQL Server or SQLite.
        Dynamically maps columns based on `config['columns']`.
        """
        record = dict(data_dict or {})
        ts_col = self.get_timestamp_column()
        if ts_col not in record or not record[ts_col]:
            record[ts_col] = record.get("batching_time") or datetime.now()

        schema_cols = self.get_schema_columns()

        fields = []
        placeholders = []
        values = []
        for col in schema_cols:
            field = col["db_field"]
            if field in record or field in ("batch_no", ts_col):
                fields.append(field)
                placeholders.append("?")
                values.append(self._coerce_value(col, record.get(field)))

        conn = None
        try:
            conn = self.get_connection()
            if self.use_sqlite:
                table_name = "batching_data"
                fields_str = ", ".join(fields)
            else:
                table_name = "[dbo].[batching_data]"
                fields_str = ", ".join(f"[{f}]" for f in fields)

            placeholders_str = ", ".join(placeholders)
            query = f"INSERT INTO {table_name} ({fields_str}) VALUES ({placeholders_str})"
            logger.info(f"Inserting batch {record.get('batch_no')} into {table_name}")

            cursor = conn.cursor()
            cursor.execute(query, values)
            conn.commit()
            logger.info("Successfully inserted record into database.")
            return True
        except Exception as e:
            logger.error(f"Error inserting into database: {e}", exc_info=True)
            if conn:
                try:
                    conn.rollback()
                except Exception:
                    pass
            raise e
        finally:
            if conn:
                conn.close()

    def insert_batching_data_bulk(self, records_list):
        """
        Inserts multiple batch records efficiently using dynamic columns from `config['columns']`.
        Supports `records_list` as either:
          - a list of dicts `{db_field: value, ...}`, OR
          - a list of tuples/lists ordered according to `self.get_schema_columns()`.
        """
        if not records_list:
            return 0

        schema_cols = self.get_schema_columns()
        fields = [c["db_field"] for c in schema_cols]

        normalized_rows = []
        first = records_list[0]
        if isinstance(first, dict):
            for rec in records_list:
                row_tuple = tuple(self._coerce_value(c, rec.get(c["db_field"])) for c in schema_cols)
                normalized_rows.append(row_tuple)
        else:
            expected_len = len(schema_cols)
            for rec in records_list:
                rec_seq = list(rec)
                if len(rec_seq) < expected_len:
                    # Pad any extra newly configured columns with defaults
                    for extra_col in schema_cols[len(rec_seq):]:
                        rec_seq.append(self._coerce_value(extra_col, None))
                elif len(rec_seq) > expected_len:
                    rec_seq = rec_seq[:expected_len]
                normalized_rows.append(tuple(rec_seq))

        conn = None
        try:
            conn = self.get_connection()
            if self.use_sqlite:
                table_name = "batching_data"
                fields_str = ", ".join(fields)
            else:
                table_name = "[dbo].[batching_data]"
                fields_str = ", ".join(f"[{f}]" for f in fields)

            placeholders_str = ", ".join(["?"] * len(fields))
            query = f"INSERT INTO {table_name} ({fields_str}) VALUES ({placeholders_str})"
            cursor = conn.cursor()
            cursor.executemany(query, normalized_rows)
            conn.commit()
            logger.info(f"Successfully bulk inserted {len(normalized_rows)} records into {table_name}.")
            return len(normalized_rows)
        except Exception as e:
            logger.error(f"Error bulk inserting records: {e}", exc_info=True)
            if conn:
                try:
                    conn.rollback()
                except Exception:
                    pass
            raise e
        finally:
            if conn:
                conn.close()

    def get_stats(self):
        """
        Returns basic statistics about the `batching_data` table.
        """
        conn = None
        ts_col = self.get_timestamp_column()
        try:
            conn = self.get_connection()
            table_name = "batching_data" if self.use_sqlite else "[dbo].[batching_data]"
            ts_expr = ts_col if self.use_sqlite else f"[{ts_col}]"
            cursor = conn.cursor()
            cursor.execute(f"SELECT COUNT(*), MIN({ts_expr}), MAX({ts_expr}), MIN(batch_no), MAX(batch_no) FROM {table_name}")
            row = cursor.fetchone()
            if row:
                return {
                    "count": row[0],
                    "min_time": row[1],
                    "max_time": row[2],
                    "min_batch": row[3],
                    "max_batch": row[4],
                    "engine": "SQLite" if self.use_sqlite else "SQL Server"
                }
            return {"count": 0, "engine": "SQLite" if self.use_sqlite else "SQL Server"}
        except Exception as e:
            logger.warning(f"Could not retrieve table statistics: {e}")
            return {"error": str(e)}
        finally:
            if conn:
                conn.close()

    def clear_data(self, start_dt: datetime = None, end_dt: datetime = None):
        """
        Clears records from batching_data table, optionally bounded by start_dt and end_dt.
        """
        conn = None
        ts_col = self.get_timestamp_column()
        try:
            conn = self.get_connection()
            table_name = "batching_data" if self.use_sqlite else "[dbo].[batching_data]"
            ts_expr = ts_col if self.use_sqlite else f"[{ts_col}]"
            cursor = conn.cursor()
            if start_dt and end_dt:
                query = f"DELETE FROM {table_name} WHERE {ts_expr} >= ? AND {ts_expr} < ?"
                cursor.execute(query, (start_dt.strftime('%Y-%m-%d %H:%M:%S'), end_dt.strftime('%Y-%m-%d %H:%M:%S')))
            elif start_dt:
                query = f"DELETE FROM {table_name} WHERE {ts_expr} >= ?"
                cursor.execute(query, (start_dt.strftime('%Y-%m-%d %H:%M:%S'),))
            else:
                query = f"DELETE FROM {table_name}"
                cursor.execute(query)
            conn.commit()
            deleted_count = cursor.rowcount
            logger.info(f"Deleted records from {table_name}. Affected rows: {deleted_count}")
            return deleted_count
        except Exception as e:
            logger.error(f"Error clearing data from {table_name}: {e}", exc_info=True)
            raise e
        finally:
            if conn:
                conn.close()
