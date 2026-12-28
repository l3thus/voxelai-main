@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "RUN=veri\egitim-20261228-165105-421114"
set "OUT=%RUN%\yerel-3060"
if not exist "%OUT%" mkdir "%OUT%"
if /I "%~1"=="--dur" (
    echo dur>"%OUT%\DUR"
    exit /b 0
)
if exist "%OUT%\DUR" (
    if /I not "%~1"=="--devam" (
        echo Duraklatildi. Devam icin YEREL_3060.cmd --devam
        exit /b 1
    )
    del "%OUT%\DUR"
)
if exist "%OUT%\kabul.json" (
    type "%OUT%\kabul.json"
    exit /b 0
)
if not exist "%OUT%\egitim.json" (
    python -u -B -X utf8 Egitim9B\yerel_egit.py
    if errorlevel 1 exit /b 1
)
python -u -B -X utf8 Egitim9B\yerel_olc.py "%RUN%"
exit /b %errorlevel%
