@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Voxel - Yerel Asistan
python -X utf8 -B app\astra.py
if errorlevel 1 pause

