@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if /i "%~1"=="--alistirma" (
  python -X utf8 -B Egitim9B\dongu.py --alistirma
) else if /i "%~1"=="--geri" (
  python -X utf8 -B Egitim9B\dongu.py --geri
) else if "%~1"=="" (
  python -X utf8 -B Egitim9B\dongu.py
) else (
  python -X utf8 -B Egitim9B\dongu.py "%~f1"
)
pause
