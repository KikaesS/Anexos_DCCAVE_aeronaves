@echo off
setlocal
cd /d "%~dp0"
set "CODIGO4_ROOT=%~dp0..\.."
set "PYTHON_747=python"
if exist "%CODIGO4_ROOT%\.venv\Scripts\python.exe" (
  set "PYTHON_747=%CODIGO4_ROOT%\.venv\Scripts\python.exe"
) else if exist "%CODIGO4_ROOT%\..\Codigo_3\.venv\Scripts\python.exe" (
  set "PYTHON_747=%CODIGO4_ROOT%\..\Codigo_3\.venv\Scripts\python.exe"
)
"%PYTHON_747%" -B ensayo_747.py --codigo "%CODIGO4_ROOT%"
if errorlevel 1 goto fallo
"%PYTHON_747%" -B ensayo_campo_747.py --codigo "%CODIGO4_ROOT%" --salida resultados
if errorlevel 1 goto fallo
"%PYTHON_747%" -B comprobar_ensayo.py --codigo "%CODIGO4_ROOT%"
if errorlevel 1 goto fallo
"%PYTHON_747%" -B crear_informe.py
if errorlevel 1 goto fallo
start "" "informe_reproduccion_747.html"
exit /b 0
:fallo
echo No se pudo completar el ensayo. Revise el mensaje anterior.
pause
exit /b 1
