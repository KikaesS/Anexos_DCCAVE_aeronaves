@echo off
setlocal
cd /d "%~dp0"
if not exist ".tmp" mkdir ".tmp"
set "TEMP=%~dp0.tmp"
set "TMP=%~dp0.tmp"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHON_BIN=python"
set "PYTHON_OPTIONS="
if exist "%LOCALAPPDATA%\Programs\Python\Python310\python.exe" set "PYTHON_BIN=%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
if exist "%USERPROFILE%\AppData\Local\Programs\Python\Python310\python.exe" set "PYTHON_BIN=%USERPROFILE%\AppData\Local\Programs\Python\Python310\python.exe"
where py >nul 2>&1 && (
  py -3.10 -B -c "import sys" >nul 2>&1 && (
    set "PYTHON_BIN=py"
    set "PYTHON_OPTIONS=-3.10"
  )
)
"%PYTHON_BIN%" %PYTHON_OPTIONS% -B -m pip install --disable-pip-version-check --no-cache-dir --target "%~dp0.dependencias" -r requirements.txt
if errorlevel 1 (pause & exit /b 1)
"%PYTHON_BIN%" %PYTHON_OPTIONS% -B estabilidad.py --help
pause
