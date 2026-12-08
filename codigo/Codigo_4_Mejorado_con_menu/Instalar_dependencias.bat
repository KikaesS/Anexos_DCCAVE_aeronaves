@echo off
REM Preparacion inicial: requiere Python instalado y acceso a paquetes.
REM Crea el entorno .venv de codigo_4_MEJORADO e instala requirements.txt.
REM No es necesario ejecutarlo antes de cada calculo.
setlocal
cd /d "%~dp0"
py -3 -m venv .venv
if errorlevel 1 goto fin
".venv\Scripts\python.exe" -m pip install -r requirements.txt
:fin
pause
