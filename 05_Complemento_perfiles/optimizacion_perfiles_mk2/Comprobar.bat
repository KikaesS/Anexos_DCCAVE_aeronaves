@echo off
setlocal
cd /d "%~dp0"
title Diagnostico de MK2
"%~dp0OptimizadorPerfilesMK2.exe" doctor --project "%~dp0."
if errorlevel 1 (
  echo.
  echo Faltan componentes. Ejecuta Configurar.bat y revisa INSTRUCCIONES.txt.
  pause
  exit /b 1
)
echo.
echo Archivos encontrados. Esto no comprueba convergencia ni licencias de MSES.
echo Revisando la seleccion inicial, sin ejecutar simulaciones...
"%~dp0OptimizadorPerfilesMK2.exe" preview --project "%~dp0."
if errorlevel 1 (
  pause
  exit /b 1
)
echo.
echo Diagnostico y seleccion correctos. Puedes abrir Iniciar.bat.
pause
