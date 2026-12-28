@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Voxel - Colab 9B
python -X utf8 -B app\astra.py --colab
if errorlevel 1 pause
