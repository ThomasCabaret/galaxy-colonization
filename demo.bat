@echo off
cd /d "%~dp0"
set "GALAXY_PYTHON=python"
if exist .venv\Scripts\python.exe set "GALAXY_PYTHON=.venv\Scripts\python.exe"
if not exist outputs\demo.replay.npz %GALAXY_PYTHON% -m galaxyspread batch --demo
set "GALAXY_REPLAY=outputs\demo.replay.npz"
if exist outputs\demo-earth.replay.npz set "GALAXY_REPLAY=outputs\demo-earth.replay.npz"
%GALAXY_PYTHON% -m galaxyspread gui --replay %GALAXY_REPLAY%
if errorlevel 1 pause
