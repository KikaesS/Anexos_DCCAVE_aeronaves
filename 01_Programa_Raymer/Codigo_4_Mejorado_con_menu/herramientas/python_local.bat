@echo off
rem Llamado desde los lanzadores: conserva PYEXE en su entorno local.
set "PYEXE=%~dp0..\.venv\Scripts\python.exe"
if exist "%PYEXE%" exit /b 0
set "PYEXE=%~dp0..\..\Codigo_3\.venv\Scripts\python.exe"
if exist "%PYEXE%" exit /b 0
set "PYEXE=C:\Users\<usuario>\Desktop\Memoria_AAFR_redactar\codigo\Codigo_3\.venv\Scripts\python.exe"
if exist "%PYEXE%" exit /b 0
set "PYEXE=python"
exit /b 0
