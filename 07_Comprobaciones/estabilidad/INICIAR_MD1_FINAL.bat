@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"
set "PYTHON_BIN=%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
if not exist "%PYTHON_BIN%" set "PYTHON_BIN=python"
:menu
cls
echo MD-1 FINAL - ALAS MD1_ih30
echo 1. Ver memoria del nuevo avion
echo 2. Ver resultados y matrices
echo 3. Recalcular campana y memoria
echo 4. Ver instrucciones
echo 5. Salir
echo 6. Ver estudio con amortiguador
choice /C 123456 /N /M "Elige una opcion: "
if errorlevel 6 (start "" "%~dp0campana_md1_final\resultados\aumentado\informe.html" & goto menu)
if errorlevel 5 exit /b
if errorlevel 4 (start "" "%~dp0campana_md1_final\LEEME.txt" & goto menu)
if errorlevel 3 goto calcular
if errorlevel 2 (start "" "%~dp0campana_md1_final\resultados\informe.html" & goto menu)
start "" "%~dp0campana_md1_final\Memoria_MD1_Final.pdf"
goto menu
:calcular
"%PYTHON_BIN%" -B "%~dp0campana_md1_final\actualizar_md1.py"
if errorlevel 1 goto fin
"%PYTHON_BIN%" -B "%~dp0campana_md1_final\preparar_informe.py"
if errorlevel 1 goto fin
"%PYTHON_BIN%" -B "%~dp0campana_md1_final\verificar_md1.py"
:fin
pause
goto menu
