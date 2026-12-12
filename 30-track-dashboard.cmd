@echo off
setlocal
set "NO_COLOR="
set "TERM=xterm-256color"
cd /d "%~dp0"
title AiRT 30-track dashboard
echo Loading 30-track jobs...
uv run python -u scripts/30-track/dashboard.py %*
if errorlevel 1 pause
