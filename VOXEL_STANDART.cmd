@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Voxel - Standart
python -X utf8 -B app\astra.py --standard
if errorlevel 1 pause
