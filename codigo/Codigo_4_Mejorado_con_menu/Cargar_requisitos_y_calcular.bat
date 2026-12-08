@echo off
setlocal
cd /d "%~dp0"
call herramientas\python_local.bat
set "PYTHONDONTWRITEBYTECODE=1"
"%PYEXE%" configurar_caso.py
if errorlevel 1 pause
