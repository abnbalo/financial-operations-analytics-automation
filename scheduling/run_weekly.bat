@echo off
REM FinServe weekly pipeline - called by Windows Task Scheduler.
REM Edit the two paths below for your machine.
set PROJECT_DIR=C:\Projects\financial-operations-analytics-automation
set PYTHON=C:\Python312\python.exe

cd /d "%PROJECT_DIR%"
"%PYTHON%" run_pipeline.py
set RC=%ERRORLEVEL%
if %RC% NEQ 0 (
  echo %DATE% %TIME% pipeline FAILED with exit code %RC% >> logs\scheduler_failures.txt
)
exit /b %RC%
