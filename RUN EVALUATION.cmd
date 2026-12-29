@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Follow README.md to install this standalone package in .venv first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m ai_evaluation --all-splits
if errorlevel 1 (
    echo Evaluation failed. Check the message above.
    pause
    exit /b 1
)
echo.
echo The overview is in report.pdf. Open diagnostics.csv for specific failures.
echo Full results are in report.json and report.csv.
if /I "%~1"=="--verify" exit /b 0
start "" "%~dp0report.pdf"
echo The two staged workstation clips are in fixtures\media.
pause
