@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Proveryayu obnovlenie na GitHub...
python -m core.updater
echo.
echo Esli obnovlenie skachalos, perezapusti bota: python bootstrap.py
pause
