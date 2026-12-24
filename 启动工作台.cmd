@echo off
setlocal
cd /d "%~dp0"
title Video Studio
echo Opening http://127.0.0.1:18761/
echo Keep this window open while using the studio.
python -X utf8 server.py --open
if errorlevel 1 pause
endlocal

