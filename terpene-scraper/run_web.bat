@echo off
rem Starts the web UI at http://127.0.0.1:8000 . Close this window to stop it.
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (set PY=.venv\Scripts\python.exe) else (set PY=python)
start "" http://127.0.0.1:8000
%PY% web.py
