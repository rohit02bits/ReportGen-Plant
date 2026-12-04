import unittest
import os
import yaml
import shutil
import sqlite3
import pandas as pd
from datetime import datetime, date, timedelta
from db_client import DatabaseClient
from opc_client import OPCClient
from opc_collector import OPCCollector
from report_generator import ReportGenerator
from scheduler import Scheduler
from mock_db_setup import generate_batches_for_day, generate_single_batch, setup_and_populate_db

class TestPlantBatchingSystem(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Load configuration
        with open("config.yaml", "r", encoding="utf-8") as f:
            cls.config = yaml.safe_load(f)
            
        # Ensure fallback_to_sqlite is true and use a test db file
        cls.config["database"]["sqlite_db_path"] = "test_plant.db"
        cls.config["database"]["fallback_to_sqlite"] = True
        
        # Override output dir for testing reports
        cls.config["reporting"]["output_dir"] = "./test_reports"
        
        # Remove existing test db and test reports if they exist
        if os.path.exists("test_plant.db"):
            try:
                os.remove("test_plant.db")
            except Exception:
                pass
        if os.path.exists("./test_reports"):
            try:
                shutil.rmtree("./test_reports")
            except Exception:
                pass
            
        # Create fresh SQLite test db schema using DatabaseClient.init_schema()
        db = DatabaseClient(cls.config)
        db.use_sqlite = True
        db.init_schema()

    @classmethod
    def tearDownClass(cls):
        # Cleanup test db and test reports
        if os.path.exists("test_plant.db"):
            try:
                os.remove("test_plant.db")
            except Exception:
                pass
        if os.path.exists("./test_reports"):
            try:
                shutil.rmtree("./test_reports")
            except Exception:
                pass

    def test_schema_sql_compatibility(self):
        """Test that schema.sql is 100% valid SQLite SQL and executes cleanly with no syntax errors."""
        temp_db_path = "temp_schema_test.db"
        if os.path.exists(temp_db_path):
            os.remove(temp_db_path)
            
        conn = sqlite3.connect(temp_db_path)
        with open("schema.sql", "r", encoding="utf-8") as f:
            sql_script = f.read()
            
        # Executes entire script
        conn.executescript(sql_script)
        
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM batching_data")
        count = cursor.fetchone()[0]
        self.assertGreater(count, 0)
        
        conn.close()
        if os.path.exists(temp_db_path):
            os.remove(temp_db_path)

    def test_database_client_insert_and_query(self):
        db = DatabaseClient(self.config)
        db.use_sqlite = True
        
        # Create test record
        test_data = {
            "batch_no": 999,
            "batching_time": datetime.now(),
            "empty_val_1": 1.1,
            "wst_bqt_h_1": 2.2,
            "qtz": 3.3,
            "wst_bqt_h_2": 4.4,
            "empty_val_2": 5.5,
            "an_coal": 6.6,
            "wst_bqt_h_3": 7.7,
            "harfer_cok": 8.8,
            "wst_bqt_l": 9.9,
            "wst_fbl": 10.1
        }
        
        # Test Insertion
        success = db.insert_batching_data(test_data)
        self.assertTrue(success)
        
        # Test Query
        start_dt = datetime.now() - timedelta(minutes=5)
        end_dt = datetime.now() + timedelta(minutes=5)
        df = db.get_batching_data(start_dt, end_dt)
        
        self.assertFalse(df.empty)
        self.assertTrue((df["batch_no"] == 999).any())

    def test_database_bulk_insert_and_stats(self):
        db = DatabaseClient(self.config)
        db.use_sqlite = True
        
        mock_batches = generate_batches_for_day(date(2026, 5, 15), min_interval=10, max_interval=15)
        self.assertGreater(len(mock_batches), 50)
        
        inserted = db.insert_batching_data_bulk(mock_batches)
        self.assertEqual(inserted, len(mock_batches))
        
        stats = db.get_stats()
        self.assertGreaterEqual(stats["count"], len(mock_batches))
        self.assertIsNotNone(stats["min_time"])
        self.assertIsNotNone(stats["max_time"])

    def test_opc_client_simulation(self):
        client = OPCClient(self.config, force_simulation=True)
        client.connect()
        self.assertTrue(client.connected)
        self.assertTrue(client.simulation_mode)
        
        tags_to_read = list(self.config["opc"]["tag_mappings"].values())
        values = client.read_tags(tags_to_read)
        
        self.assertEqual(len(values), len(tags_to_read))
        batch_no_tag = self.config["opc"]["tag_mappings"]["batch_no"]
        self.assertIsNotNone(values[batch_no_tag])
        
        client.disconnect()
        self.assertFalse(client.connected)

    def test_report_generator(self):
        db = DatabaseClient(self.config)
        db.use_sqlite = True
        
        # Insert a record
        db.insert_batching_data({
            "batch_no": 1001,
            "batching_time": datetime.now(),
            "empty_val_1": 0.0,
            "wst_bqt_h_1": 700.0,
            "qtz": 250.0,
            "wst_bqt_h_2": 0.0,
            "empty_val_2": 0.0,
            "an_coal": 0.0,
            "wst_bqt_h_3": 1400.0,
            "harfer_cok": 290.0,
            "wst_bqt_l": 650.0,
            "wst_fbl": 250.0
        })
        
        # Fetch the data
        start_dt = datetime.now() - timedelta(minutes=5)
        end_dt = datetime.now() + timedelta(minutes=5)
        df = db.get_batching_data(start_dt, end_dt)
        
        # Generate report
        rep = ReportGenerator(self.config)
        filepath = rep.generate_excel_report("Test Shift", start_dt, end_dt, df)
        
        self.assertTrue(os.path.exists(filepath))
        self.assertTrue(filepath.endswith(".xlsx"))

    def test_opc_da_candidates_and_yaml_path_repair(self):
        cfg = {
            "database": {
                "engine": "sqlite",
                "sqlite_db_path": "D:\\MyPythonProject\u2029lantDB"
            },
            "opc": {
                "protocol": "opc_da",
                "server": "ABB.AC800MC_OpcDaServer.3",
                "host": "localhost",
                "simulation": {"enabled": True}
            }
        }
        db = DatabaseClient(cfg)
        self.assertTrue(db.sqlite_path.endswith("D:\\MyPythonProject\\PlantDB"))

        client = OPCClient(cfg)
        candidates = client._build_da_candidates()
        self.assertIn("ABB.AC800MC_OpcDaServer.3", candidates)
        self.assertIn("ABB.AC800MC_OpcDaServer", candidates)
        self.assertIn("ABB.DriveOPC", candidates)
        self.assertTrue(client._is_local_host())

        # Verify automatic stripping of server ProgID prefix from tag names (prioritizes stripped tag first)
        prefixed_tag = "ABB.AC800MC_OpcDaServer.3.Applications.Application_1.AI1.Value"
        tag_candidates = client._candidate_tag_names(prefixed_tag)
        self.assertEqual(tag_candidates[0], "Applications.Application_1.AI1.Value")
        self.assertIn(prefixed_tag, tag_candidates)

    def test_dual_bool_rising_edge_triggers(self):
        """Test that BatchCompleted or BinLevelFull LOW -> HIGH transitions each trigger a DB row insert."""
        collector = OPCCollector(self.config, force_simulation=True)
        collector.db_client.use_sqlite = True
        collector.last_batch_no = 5000

        self.assertIn("BatchCompleted", collector.trigger_tags)
        self.assertIn("BinLevelFull", collector.trigger_tags)

        base_tags = {
            self.config["opc"]["tag_mappings"]["batch_no"]: None,
            self.config["opc"]["tag_mappings"]["wst_bqt_h_1"]: 701.25,
            self.config["opc"]["tag_mappings"]["qtz"]: 255.50,
            "BatchCompleted": False,
            "BinLevelFull": False,
        }

        # 1. Baseline poll: both LOW (False) -> no insert
        collector._process_trigger_tag(dict(base_tags))
        self.assertEqual(collector.last_batch_no, 5000)

        # 2. BatchCompleted transitions LOW -> HIGH (False -> True) -> inserts batch 5001
        cycle2 = dict(base_tags, BatchCompleted=True)
        collector._process_trigger_tag(cycle2)
        self.assertEqual(collector.last_batch_no, 5001)

        # 3. BatchCompleted stays HIGH (True -> True) -> no duplicate insert
        collector._process_trigger_tag(cycle2)
        self.assertEqual(collector.last_batch_no, 5001)

        # 4. BatchCompleted returns LOW, BinLevelFull transitions LOW -> HIGH (0 -> 1) -> inserts batch 5002
        cycle4 = dict(base_tags, BatchCompleted=False, BinLevelFull=1)
        collector._process_trigger_tag(cycle4)
        self.assertEqual(collector.last_batch_no, 5002)

        # 5. Verify both rows (5001 and 5002) exist in SQLite with the captured bin values
        df = collector.db_client.get_batching_data(
            datetime.now() - timedelta(minutes=5),
            datetime.now() + timedelta(minutes=5),
        )
        self.assertTrue((df["batch_no"] == 5001).any())
        self.assertTrue((df["batch_no"] == 5002).any())

    def test_status_tracker_and_monitor_ui_telemetry(self):
        """Test that SystemStatusTracker accurately records OPC, Database, and Report status updates."""
        from monitor_ui import get_status_tracker, OperatorMonitorUI

        tracker = get_status_tracker()
        tracker.update_opc(
            state="CONNECTED",
            protocol="opc_da_win32",
            server="ABB.AC800MC_OpcDaServer.3",
            trigger_tags={"BatchCompleted": 1, "BinLevelFull": 0},
            last_triggered_by="BatchCompleted",
        )
        tracker.record_db_capture(batch_no=6001, batch_time_str="2026-11-26 21:40:00", engine_label="SQLite")

        sched = Scheduler(self.config)
        sched.db_client.use_sqlite = True
        filepath = sched.run_shift_report("Shift A", date(2026, 5, 15))
        self.assertTrue(os.path.exists(filepath))

        snap = tracker.get_snapshot()
        self.assertEqual(snap["opc"]["state"], "CONNECTED")
        self.assertEqual(snap["opc"]["last_triggered_by"], "BatchCompleted")
        self.assertEqual(snap["database"]["state"], "CAPTURING")
        self.assertEqual(snap["database"]["last_batch_no"], 6001)
        self.assertEqual(snap["reporting"]["state"], "SUCCESS")
        self.assertEqual(snap["reporting"]["last_report_shift"], "Shift A")

        ui = OperatorMonitorUI(self.config, auto_start_services=False)
        ui.db_client.use_sqlite = True
        rows = ui.probe_database_status()
        self.assertIsInstance(rows, list)
        self.assertGreater(len(rows), 0)

    def test_dynamic_column_addition_deletion_and_sql_generation(self):
        """Test adding new columns (including past Excel col Z) and deleting columns purely via config."""
        import copy
        import openpyxl

        dyn_db_path = "test_dynamic_cols.db"
        if os.path.exists(dyn_db_path):
            os.remove(dyn_db_path)

        try:
            # 1. Start with standard config and create initial table + 1 row
            cfg_v1 = copy.deepcopy(self.config)
            cfg_v1["database"]["engine"] = "sqlite"
            cfg_v1["database"]["sqlite_db_path"] = dyn_db_path
            db_v1 = DatabaseClient(cfg_v1)
            db_v1.init_schema()
            db_v1.insert_batching_data({
                "batch_no": 1,
                "batching_time": "2026-05-15 08:00:00",
                "wst_bqt_h_1": 700.0,
                "qtz": 250.0,
            })

            # 2. Modify config: DELETE `empty_val_1`, `empty_val_2`, `wst_fbl` and ADD `dolomite` (col Z) + `limestone` (col AB)
            cfg_v2 = copy.deepcopy(cfg_v1)
            cfg_v2["columns"] = [
                c for c in cfg_v2["columns"]
                if c["db_field"] not in ("empty_val_1", "empty_val_2", "wst_fbl")
            ] + [
                {
                    "excel_col": "Z",
                    "db_field": "dolomite",
                    "excel_header": "DOLOMITE",
                    "type": "float",
                    "format": "0.00",
                    "opc_tag": "Plant.Dolomite",
                    "avg_summary": True,
                    "sum_summary": True,
                },
                {
                    "excel_col": "AB",
                    "db_field": "limestone",
                    "excel_header": "LIMESTONE",
                    "type": "float",
                    "format": "0.00",
                    "opc_tag": "Plant.Limestone",
                    "avg_summary": True,
                },
            ]

            # Sync schema with drop_removed=True: adds dolomite & limestone, drops deleted columns
            db_v2 = DatabaseClient(cfg_v2)
            db_v2.init_schema(drop_removed=True)

            conn = sqlite3.connect(dyn_db_path)
            actual_cols = [r[1] for r in conn.execute("PRAGMA table_info(batching_data);").fetchall()]
            conn.close()
            self.assertIn("dolomite", actual_cols)
            self.assertIn("limestone", actual_cols)
            self.assertNotIn("empty_val_1", actual_cols)
            self.assertNotIn("wst_fbl", actual_cols)

            # 3. Verify OPC simulation & collector dynamically pick up added columns and ignore deleted ones
            opc_sim = OPCClient(cfg_v2, force_simulation=True)
            opc_sim.connect()
            from opc_client import resolve_active_tag_mappings
            active_map = resolve_active_tag_mappings(cfg_v2)
            self.assertIn("dolomite", active_map)
            self.assertEqual(active_map["dolomite"], "Plant.Dolomite")
            self.assertNotIn("empty_val_1", active_map)
            sim_reads = opc_sim.read_tags(list(active_map.values()))
            self.assertIn("Plant.Dolomite", sim_reads)
            opc_sim.disconnect()

            # 4. Insert row with new columns and generate Excel report (verifying multi-letter col AB + AVERAGE & TOTAL rows)
            db_v2.insert_batching_data({
                "batch_no": 2,
                "batching_time": "2026-05-15 09:00:00",
                "wst_bqt_h_1": 705.0,
                "qtz": 260.0,
                "dolomite": 123.45,
                "limestone": 321.10,
            })
            df = db_v2.get_batching_data(datetime(2026, 5, 15, 6, 0, 0), datetime(2026, 5, 15, 14, 0, 0))
            self.assertIn("dolomite", df.columns)
            self.assertIn("limestone", df.columns)
            self.assertNotIn("empty_val_1", df.columns)

            rep = ReportGenerator(cfg_v2)
            xlsx_path = rep.generate_excel_report("Dynamic Shift", datetime(2026, 5, 15, 6, 0), datetime(2026, 5, 15, 14, 0), df)
            wb = openpyxl.load_workbook(xlsx_path)
            ws = wb.active
            self.assertEqual(ws["Z5"].value, "DOLOMITE")
            self.assertEqual(ws["AB5"].value, "LIMESTONE")
            self.assertEqual(ws["D8"].value, "AVERAGE")
            self.assertEqual(ws["D9"].value, "TOTAL")
            self.assertTrue(str(ws["Z9"].value).startswith("=SUM("))
            wb.close()

            # 5. Verify generated SQLite & SQL Server DDL scripts include new columns and execute cleanly
            tsql_script = db_v2.generate_sql_script(dialect="sqlserver", removed_columns=["empty_val_1"])
            self.assertIn("[dolomite]", tsql_script)
            self.assertIn("[limestone]", tsql_script)
            self.assertIn("DROP COLUMN [empty_val_1]", tsql_script)

            sqlite_script = db_v2.generate_sql_script(dialect="sqlite")
            self.assertIn("dolomite REAL", sqlite_script)
            script_test_db = "test_gen_script.db"
            if os.path.exists(script_test_db):
                os.remove(script_test_db)
            c2 = sqlite3.connect(script_test_db)
            c2.executescript(sqlite_script)
            cnt = c2.execute("SELECT COUNT(*) FROM batching_data").fetchone()[0]
            c2.close()
            os.remove(script_test_db)
            self.assertEqual(cnt, 5)
        finally:
            if os.path.exists(dyn_db_path):
                os.remove(dyn_db_path)

if __name__ == "__main__":
    unittest.main()
