@echo off
title Plant Batching Operator Status Monitor
cd /d "%~dp0"

if exist ReportGeneratorUI.exe (
    echo Starting Operator Status Monitoring UI ^(ReportGeneratorUI.exe^)...
    start "" "%~dp0ReportGeneratorUI.exe" %*
    exit /b 0
)

if exist ReportGenerator.exe (
    echo Starting Operator Status Monitoring UI ^(ReportGenerator.exe --ui^)...
    "%~dp0ReportGenerator.exe" --ui %*
    exit /b %ERRORLEVEL%
)

echo Starting Operator Status Monitoring UI ^(Python^)...
python main.py --ui %*
