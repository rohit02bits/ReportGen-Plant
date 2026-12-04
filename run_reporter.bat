@echo off
title Plant Batching Report Generator
cls

:: Auto-detect runner (compiled executable vs. Python script)
cd /d "%~dp0"
set RUNNER=python main.py
set IS_EXE=0
if exist ReportGenerator.exe (
    set RUNNER=ReportGenerator.exe
    set IS_EXE=1
)

:menu
echo ===================================================
echo   PLANT BATCHING REPORT GENERATOR (SQL SERVER/EXCEL)
echo ===================================================
echo.
echo Current Runner: %RUNNER%
echo.
echo Please select an action:
echo  1. Run Shift A Report (6 AM - 2 PM Today)
echo  2. Run Shift B Report (2 PM - 10 PM Today)
echo  3. Run Shift C Report (10 PM Yesterday - 6 AM Today)
echo  4. Run Daily Report (24 hours Yesterday)
echo  5. Run Currently Due Report (Auto-Detect)
echo  6. Start Background Scheduler Service
echo  7. Initialize Mock SQLite Database (Create Tables + 7-Day Mock Data)
echo  8. Initialize SQL Server Schema & Tables (PlantDB)
echo  9. Populate SQL Server with Mock Data (PlantDB)
echo  10. View Connected Database Status & Record Counts
echo  11. Start OPC DA Data Collector (Production/Live)
echo  12. Start OPC DA Data Collector (Simulation Mode)
echo  13. Stream Live Mock Batches into DB (Continuous test generator)
echo  14. Launch Operator Status Monitoring UI (Desktop Dashboard)
echo  15. Exit
echo.
echo ===================================================
set /p choice="Enter choice (1-15): "

if "%choice%"=="1" goto shift_a
if "%choice%"=="2" goto shift_b
if "%choice%"=="3" goto shift_c
if "%choice%"=="4" goto daily
if "%choice%"=="5" goto current
if "%choice%"=="6" goto service
if "%choice%"=="7" goto mock_sqlite
if "%choice%"=="8" goto init_sqlserver
if "%choice%"=="9" goto mock_sqlserver
if "%choice%"=="10" goto db_status
if "%choice%"=="11" goto opc_collect
if "%choice%"=="12" goto opc_sim
if "%choice%"=="13" goto mock_stream
if "%choice%"=="14" goto monitor_ui
if "%choice%"=="15" goto exit
echo Invalid choice. Please try again.
pause
goto menu


:shift_a
echo.
echo Running Shift A Report...
%RUNNER% --run-shift "Shift A"
pause
goto menu

:shift_b
echo.
echo Running Shift B Report...
%RUNNER% --run-shift "Shift B"
pause
goto menu

:shift_c
echo.
echo Running Shift C Report...
%RUNNER% --run-shift "Shift C"
pause
goto menu

:daily
echo.
echo Running Daily Report...
%RUNNER% --run-shift "Daily"
pause
goto menu

:current
echo.
echo Detecting and running currently due report...
%RUNNER% --run-current
pause
goto menu

:service
echo.
echo Starting Background Scheduler Service...
echo Close this window or press Ctrl+C to terminate.
echo.
%RUNNER% --service
pause
goto menu

:mock_sqlite
echo.
echo Initializing SQLite database and loading mock records...
%RUNNER% --sqlite --mock-data
pause
goto menu

:init_sqlserver
echo.
echo Initializing SQL Server tables and indexes (PlantDB)...
%RUNNER% --init-db
pause
goto menu

:mock_sqlserver
echo.
echo Populating SQL Server with realistic mock plant data...
%RUNNER% --mock-data --mock-days 7
pause
goto menu

:db_status
echo.
echo Checking database connection and table record counts...
%RUNNER% --db-stats
pause
goto menu

:opc_collect
echo.
echo Starting OPC DA Data Collector...
echo Close this window or press Ctrl+C to terminate.
echo.
%RUNNER% --collect-opc
pause
goto menu

:opc_sim
echo.
echo Starting OPC DA Data Collector in SIMULATION Mode...
echo Close this window or press Ctrl+C to terminate.
echo.
%RUNNER% --collect-opc --opc-sim
pause
goto menu

:mock_stream
echo.
echo Streaming continuous mock batches into database (every 10s)...
echo Close this window or press Ctrl+C to stop.
echo.
python mock_db_setup.py --stream --interval 10
pause
goto menu

:monitor_ui
echo.
echo Launching Desktop Operator Status Monitoring UI...
if exist ReportGeneratorUI.exe (
    start "" ReportGeneratorUI.exe
) else (
    %RUNNER% --ui
)
pause
goto menu

:exit
echo.
echo Exiting. Have a nice day!
exit
