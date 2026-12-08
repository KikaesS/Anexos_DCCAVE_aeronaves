@echo off
setlocal
cd /d "%~dp0"
call herramientas\python_local.bat
set "PYTHONDONTWRITEBYTECODE=1"
set "MPLCONFIGDIR=%~dp0tmp_pruebas\matplotlib"
"%PYEXE%" main.py --casos-zara --salida resultados_zara --comparar-excel "datos\referencia\A-C_Preliminary_Sizing.xlsx"
pause
