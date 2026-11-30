@echo off
cd /d "%~dp0"
set "GALAXY_PYTHON=python"
if exist .venv\Scripts\python.exe set "GALAXY_PYTHON=.venv\Scripts\python.exe"
if not exist outputs\demo.replay.npz %GALAXY_PYTHON% -m galaxyspread batch --demo
%GALAXY_PYTHON% -m galaxyspread gui --replay outputs\demo.replay.npz
if errorlevel 1 pause
