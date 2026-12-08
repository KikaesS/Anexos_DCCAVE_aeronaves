@echo off
setlocal
cd /d "%~dp0"
call herramientas\python_local.bat
set "PYTHONDONTWRITEBYTECODE=1"
set "MPLCONFIGDIR=%~dp0menu_app\cache_graficos"
"%PYEXE%" menu.py --abrir
if errorlevel 1 pause
