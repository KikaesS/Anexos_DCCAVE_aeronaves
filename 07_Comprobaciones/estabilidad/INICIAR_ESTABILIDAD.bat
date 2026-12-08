@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"
set "PYTHONNOUSERSITE="
set "PYTHON_BIN="
set "PYTHON_OPTIONS="
where py >nul 2>&1 && (
  py -3.10 -B -c "import sys" >nul 2>&1 && (
    set "PYTHON_BIN=py"
    set "PYTHON_OPTIONS=-3.10"
  )
)
if not defined PYTHON_BIN if exist "%LOCALAPPDATA%\Programs\Python\Python310\python.exe" set "PYTHON_BIN=%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
if not defined PYTHON_BIN if exist "%USERPROFILE%\AppData\Local\Programs\Python\Python310\python.exe" set "PYTHON_BIN=%USERPROFILE%\AppData\Local\Programs\Python\Python310\python.exe"
if not defined PYTHON_BIN set "PYTHON_BIN=python"
"%PYTHON_BIN%" %PYTHON_OPTIONS% -B estabilidad.py --help >nul
if errorlevel 1 (
  echo Instala Python 3.10 o posterior y ejecuta INSTALAR_NUMPY.bat.
  pause
  exit /b 1
)
if /i "%~1"=="--verificar" (
  "%PYTHON_BIN%" %PYTHON_OPTIONS% -B verificar.py
  exit /b
)
:menu
cls
echo ESTABILIDAD Y CONTROL DE VUELO
echo.
echo 1. Analizar el Boeing 747 publicado
echo 2. Analizar el transporte conceptual
echo 3. Dimensionar el transporte conceptual
echo 4. Elegir un JSON propio
echo 5. Ver memoria tecnica
echo 6. Abrir resultados
echo 7. Salir
echo 8. Abrir estudio MD-1 FINAL - ALAS MD1_ih30
choice /C 12345678 /N /M "Elige una opcion: "
if errorlevel 8 (start "" "%~dp0INICIAR_MD1_FINAL.bat" & goto menu)
if errorlevel 7 exit /b
if errorlevel 6 (start "" "%~dp0resultados" & goto menu)
if errorlevel 5 (start "" "%~dp0Memoria_estabilidad.pdf" & goto menu)
if errorlevel 4 goto propia
if errorlevel 3 ("%PYTHON_BIN%" %PYTHON_OPTIONS% -B estabilidad.py dimensionar "casos\transporte_conceptual.json" & goto hecho)
if errorlevel 2 ("%PYTHON_BIN%" %PYTHON_OPTIONS% -B estabilidad.py analizar "casos\transporte_conceptual.json" & goto hecho)
"%PYTHON_BIN%" %PYTHON_OPTIONS% -B estabilidad.py analizar "casos\747_publicado.json"
goto hecho
:propia
choice /C AD /N /M "(A)nalizar o (D)imensionar: "
if errorlevel 2 ("%PYTHON_BIN%" %PYTHON_OPTIONS% -B seleccionar.py dimensionar & goto hecho)
"%PYTHON_BIN%" %PYTHON_OPTIONS% -B seleccionar.py analizar
:hecho
pause
goto menu
