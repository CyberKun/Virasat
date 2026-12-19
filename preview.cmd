@echo off
setlocal
cd /d "%~dp0"
set VIRASAT_ALLOW_CLOUD=0
set HF_HUB_OFFLINE=1
set OLLAMA_NO_CLOUD=1
set DOTNET_CLI_TELEMETRY_OPTOUT=1
.venv\Scripts\python.exe preview.py %*
if errorlevel 1 pause
