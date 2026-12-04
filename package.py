import os
import sys
import shutil
import subprocess


def clean_build_dirs():
    """Cleans up previous build artifacts."""
    dirs_to_clean = ["build", "dist"]
    files_to_clean = [
        "ReportGenerator.spec",
        "ReportGeneratorUI.spec",
        "ReportGeneratorService.spec",
    ]

    for d in dirs_to_clean:
        if os.path.exists(d):
            print(f"Cleaning directory: {d}...")
            try:
                shutil.rmtree(d)
            except Exception as e:
                print(f"Error cleaning directory {d}: {e}")

    for f in files_to_clean:
        if os.path.exists(f):
            print(f"Cleaning file: {f}...")
            try:
                os.remove(f)
            except Exception as e:
                print(f"Error cleaning file {f}: {e}")


def build_executable(cmd):
    """Runs a single PyInstaller build command, installing PyInstaller if missing."""
    print(f"Executing: {' '.join(cmd)}")
    env = os.environ.copy()
    env.setdefault("PYINSTALLER_CONFIG_DIR", os.path.abspath(os.path.join("build", ".pyinstaller_cache")))
    try:
        subprocess.check_call(cmd, env=env)
    except subprocess.CalledProcessError as e:
        print(f"Error during PyInstaller build: {e}", file=sys.stderr)
        sys.exit(1)
    except FileNotFoundError:
        print("Error: PyInstaller not found. Installing via pip first...", file=sys.stderr)
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"], env=env)
            subprocess.check_call(cmd, env=env)
        except Exception as ex:
            print(f"Failed to install or run PyInstaller: {ex}", file=sys.stderr)
            sys.exit(1)


def get_common_pyinstaller_args():
    """Returns hidden-import and data bundling flags required for CLI + UI executables."""
    args = [
        f"--add-data=config.yaml{os.pathsep}.",
        "--hidden-import=monitor_ui",
        "--hidden-import=opc_collector",
        "--hidden-import=opc_client",
        "--hidden-import=mock_db_setup",
        "--hidden-import=db_client",
        "--hidden-import=report_generator",
        "--hidden-import=scheduler",
        "--hidden-import=http.server",
        "--hidden-import=webbrowser",
        "--hidden-import=sqlite3",
        "--exclude-module=matplotlib",
        "--exclude-module=scipy",
        "--exclude-module=pytest",
    ]

    # Bundle Tkinter / Tcl/Tk when available on the build host
    try:
        import tkinter  # noqa: F401
        args.extend([
            "--hidden-import=tkinter",
            "--hidden-import=tkinter.ttk",
            "--hidden-import=_tkinter",
            "--collect-all=tkinter",
        ])
        # Explicitly include Windows Python Tcl/Tk library folders if present so init.tcl is never missing
        tcl_root = os.path.join(sys.base_prefix, "tcl")
        if os.path.isdir(tcl_root):
            for entry in os.listdir(tcl_root):
                full_p = os.path.join(tcl_root, entry)
                if os.path.isdir(full_p) and entry.lower().startswith(("tcl8", "tk8")):
                    args.append(f"--add-data={full_p}{os.pathsep}{entry}")
    except ImportError:
        print("Warning: tkinter not installed in build Python; UI will use embedded Web Browser Dashboard fallback.")

    if sys.platform == "win32":
        args.extend([
            "--hidden-import=pyodbc",
            "--hidden-import=pythoncom",
            "--hidden-import=pywintypes",
            "--hidden-import=win32com",
            "--hidden-import=win32com.client",
            "--hidden-import=win32timezone",
        ])

    return args


def stage_deployment_files(dist_dir="dist"):
    """Copies configuration, launchers, SQL scripts, and docs alongside compiled executables in dist/."""
    os.makedirs(dist_dir, exist_ok=True)
    support_files = [
        "config.yaml",
        "launch_ui.bat",
        "run_reporter.bat",
        "install_service.bat",
        "uninstall_service.bat",
        "schema.sql",
        "schema_sqlserver.sql",
        "sample_db_alter_columns.sql",
        "README.md",
    ]
    copied = []
    for fname in support_files:
        if os.path.exists(fname):
            shutil.copy2(fname, os.path.join(dist_dir, fname))
            copied.append(fname)
    print(f"Staged deployment support files into '{dist_dir}': {', '.join(copied)}")


def run_build():
    """Runs the PyInstaller build commands for CLI, Desktop Monitoring UI, and Windows Service."""
    print("Starting PyInstaller packaging...")
    common_args = get_common_pyinstaller_args()

    # 1. Main CLI + UI Executable (console enabled; supports all CLI flags and launches UI if double-clicked)
    build_executable([
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--name=ReportGenerator",
        "--clean",
        *common_args,
        "main.py",
    ])

    # 2. Dedicated Operator Desktop Monitoring UI Executable (windowed / no console window)
    build_executable([
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--windowed",
        "--name=ReportGeneratorUI",
        "--clean",
        *common_args,
        "ui_launcher.py",
    ])

    # 3. Windows Service Executable (Windows only)
    if sys.platform == "win32":
        build_executable([
            sys.executable,
            "-m",
            "PyInstaller",
            "--onefile",
            "--name=ReportGeneratorService",
            "--hidden-import=win32timezone",
            "--hidden-import=monitor_ui",
            "--clean",
            "windows_service.py",
        ])

    stage_deployment_files("dist")
    print("All executables and deployment assets successfully created in 'dist' directory.")


if __name__ == "__main__":
    clean_build_dirs()
    run_build()
