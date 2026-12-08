@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>&1
if errorlevel 1 goto con_py
set "PY_CMD=python"
goto ejecutar
:con_py
where py >nul 2>&1
if errorlevel 1 goto sin_python
set "PY_CMD=py -3"
:ejecutar
%PY_CMD% -B -X utf8 integrar_md1_final.py
if errorlevel 1 goto fallo
%PY_CMD% -B -X utf8 integrar_md1_final.py --clmax-aterrizaje 2.66 --salida resultados/md1_final_clmax_266
if errorlevel 1 goto fallo
start "" "%~dp0resultados\md1_final\informe.html"
echo Informes actualizados en resultados\md1_final y resultados\md1_final_clmax_266.
pause
exit /b 0
:sin_python
echo No se encuentra Python 3.10 o superior en PATH.
pause
exit /b 2
:fallo
echo La ejecucion termino con error. Revisa el mensaje anterior.
pause
exit /b 2
