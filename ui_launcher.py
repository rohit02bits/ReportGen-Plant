"""
Dedicated Desktop GUI Entrypoint (`ReportGeneratorUI.exe`).

When packaged with PyInstaller (`--windowed`), double-clicking `ReportGeneratorUI.exe`
opens the Operator Communication & Status Monitoring UI (and starts the embedded
Web Dashboard at http://localhost:8050) without showing a console window.
"""
import os
import sys
import argparse
import logging

from main import get_base_path, setup_logging, load_config
from monitor_ui import launch_operator_ui


def main():
    parser = argparse.ArgumentParser(description="Plant Batching System — Operator Status Monitor UI")
    parser.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    parser.add_argument("--opc-sim", action="store_true", help="Run OPC collector in simulation mode")
    parser.add_argument("--web-only", action="store_true", help="Open Web Dashboard in browser instead of Tkinter window")
    parser.add_argument("--port", type=int, default=8050, help="Port for Web Dashboard (default: 8050)")
    parser.add_argument("--no-auto-start", action="store_true", help="Do not auto-start OPC collector and Scheduler on launch")
    args, _ = parser.parse_known_args()

    base_dir = get_base_path()
    os.chdir(base_dir)
    setup_logging(base_dir, logging.INFO)
    logger = logging.getLogger("ReportGenerator.UILauncher")

    config_path = args.config if os.path.isabs(args.config) else os.path.join(base_dir, args.config)
    logger.info(f"Starting Operator Monitoring UI (config: {config_path})...")
    config = load_config(config_path)

    launch_operator_ui(
        config,
        auto_start_services=not args.no_auto_start,
        force_opc_sim=args.opc_sim,
        web_only=args.web_only,
        web_port=args.port,
    )


if __name__ == "__main__":
    main()
