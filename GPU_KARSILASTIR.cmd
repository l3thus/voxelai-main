@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if "%~1"=="" (
  echo Kendi Colab ZIP dosyanı bu komutun üzerine bırak.
) else (
  echo 9B model testi ekran kartını yoğun kullanır. Önce Voxel ve oyunları kapat.
  choice /C EH /N /M "GPU testi başlatılsın mı? [E/H] "
  if errorlevel 2 exit /b
  if not errorlevel 1 exit /b
  python -X utf8 -B Egitim9B\dongu.py --gpu "%~f1"
)
pause
