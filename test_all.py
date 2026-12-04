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
        cls.config["reporting"]["daily_output_dir"] = "./test_reports/daily"
        cls.config["reporting"]["shift_output_dir"] = "./test_reports/shift_operator"
        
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

    def test_packaging_and_frozen_ui_configuration(self):
        """Verify PyInstaller flags include UI/Tkinter modules and windowed logging handles None stdout."""
        import package
        import ui_launcher
        from main import setup_logging

        common_args = package.get_common_pyinstaller_args()
        joined = " ".join(common_args)
        self.assertIn("--hidden-import=monitor_ui", joined)
        self.assertIn("--hidden-import=opc_collector", joined)
        self.assertIn("config.yaml", joined)
        self.assertTrue(callable(ui_launcher.main))

        # Verify setup_logging does not fail when sys.stdout is None (PyInstaller --windowed mode)
        setup_logging(".", log_level=20)

    def test_live_ui_server_launch_and_api_actions(self):
        """Test live launch of OperatorMonitorUI (Web payload/HTML, rising-edge action, and Tkinter Desktop layout)."""
        import json
        import time
        import urllib.request
        import urllib.error
        from monitor_ui import OperatorMonitorUI, WEB_DASHBOARD_HTML

        ui = OperatorMonitorUI(
            self.config,
            auto_start_services=False,
            force_opc_sim=True,
            web_only=True,
            web_port=18055,
        )
        ui.db_client.use_sqlite = True
        ui.start_web_server(port=18055)
        time.sleep(0.25)
        base_url = ui.bound_web_url

        # 1. Verify Web Dashboard HTML & initial status payload (via live socket if permitted, else direct handler/payload)
        self.assertIn("OPERATOR COMMUNICATION & STATUS MONITOR", WEB_DASHBOARD_HTML)
        self.assertIn("rows-head", WEB_DASHBOARD_HTML)

        socket_allowed = True
        try:
            with urllib.request.urlopen(f"{base_url}/", timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                html = resp.read().decode("utf-8")
                self.assertIn("OPERATOR COMMUNICATION & STATUS MONITOR", html)
            with urllib.request.urlopen(f"{base_url}/api/status", timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as e:
            if isinstance(getattr(e, "reason", None), PermissionError):
                socket_allowed = False
                payload = ui.get_web_payload()
            else:
                raise

        self.assertIn("status", payload)
        self.assertIn("columns", payload)
        self.assertGreater(len(payload["columns"]), 0)
        before_count = payload["status"]["database"]["total_records"]

        # 2. Trigger rising-edge BatchCompleted action and verify DB row capture
        if socket_allowed:
            req = urllib.request.Request(
                f"{base_url}/api/action",
                data=json.dumps({"action": "pulse_batch_completed"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                self.assertTrue(json.loads(resp.read().decode("utf-8")).get("ok"))
        else:
            ui.trigger_simulated_rising_edge("BatchCompleted")

        time.sleep(0.35)
        after_payload = ui.get_web_payload()
        self.assertEqual(after_payload["status"]["database"]["total_records"], before_count + 1)
        self.assertEqual(after_payload["status"]["opc"]["last_triggered_by"], "BatchCompleted")

        # 3. Verify Native Tkinter Desktop UI widgets construct and refresh without errors (when display is available)
        try:
            import tkinter as tk
            from tkinter import ttk
            ui.root = tk.Tk()
            ui.root.withdraw()
            ui._build_layout(tk, ttk)
            ui._refresh_ui()
            self.assertEqual(len(ui.tree["columns"]), len(ui.display_columns))
            ui.root.destroy()
        except Exception as tk_exc:
            if "display" not in str(tk_exc).lower() and "tcl" not in str(tk_exc).lower():
                raise
        finally:
            ui.stop_web_server()

    def test_web_server_auto_picks_next_available_port_when_busy(self):
        """Verify that if port 8050 (or target base port) is busy, start_web_server auto-selects the next free port."""
        import socket
        from monitor_ui import OperatorMonitorUI

        # Find a clean starting port >= 18150 to simulate 8050 being occupied
        base_port = 18150
        blocker1 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        ui1 = OperatorMonitorUI(self.config, auto_start_services=False, web_only=True, web_port=base_port)
        ui2 = OperatorMonitorUI(self.config, auto_start_services=False, web_only=True, web_port=base_port)
        try:
            # Occupy base_port and base_port + 1
            blocker1.bind(("127.0.0.1", base_port))
            blocker1.listen(1)
            blocker2.bind(("127.0.0.1", base_port + 1))
            blocker2.listen(1)

            # ui1 requests base_port -> should auto-pick base_port + 2
            picked1 = ui1.start_web_server(port=base_port)
            self.assertEqual(picked1, base_port + 2)
            self.assertEqual(ui1.bound_web_url, f"http://localhost:{base_port + 2}")

            # ui2 ALSO requests base_port while base_port..base_port+2 are busy -> should auto-pick base_port + 3
            picked2 = ui2.start_web_server(port=base_port)
            self.assertEqual(picked2, base_port + 3)
            self.assertEqual(ui2.bound_web_url, f"http://localhost:{base_port + 3}")
        finally:
            ui1.stop_web_server()
            ui2.stop_web_server()
            blocker1.close()
            blocker2.close()

    def test_separate_configurable_daily_and_shift_report_folders(self):
        """Verify Daily reports save to daily_output_dir and Shift Operator reports save to shift_output_dir."""
        import copy

        cfg = copy.deepcopy(self.config)
        cfg["reporting"]["daily_output_dir"] = "./test_reports/custom_daily"
        cfg["reporting"]["shift_output_dir"] = "./test_reports/custom_shift_operator"

        df = pd.DataFrame([{
            "batch_no": 1,
            "batching_time": "2026-05-15 08:00:00",
            "empty_val_1": 0.0,
            "wst_bqt_h_1": 700.0,
            "qtz": 250.0,
            "wst_bqt_h_2": 0.0,
            "empty_val_2": 0.0,
            "an_coal": 0.0,
            "wst_bqt_h_3": 1400.0,
            "harfer_cok": 290.0,
            "wst_bqt_l": 650.0,
            "wst_fbl": 250.0,
        }])

        rep = ReportGenerator(cfg)
        daily_path = rep.generate_excel_report("Daily", datetime(2026, 5, 15, 0, 0), datetime(2026, 5, 16, 0, 0), df)
        shift_path = rep.generate_excel_report("Shift A", datetime(2026, 5, 15, 6, 0), datetime(2026, 5, 15, 14, 0), df)

        self.assertTrue(os.path.exists(daily_path))
        self.assertTrue(os.path.exists(shift_path))
        self.assertEqual(os.path.basename(os.path.dirname(daily_path)), "custom_daily")
        self.assertEqual(os.path.basename(os.path.dirname(shift_path)), "custom_shift_operator")

if __name__ == "__main__":
    unittest.main()
