@echo off
setlocal
cd /d "%~dp0"
python -B -X utf8 app\gemini_ayar.py
if errorlevel 1 pause
