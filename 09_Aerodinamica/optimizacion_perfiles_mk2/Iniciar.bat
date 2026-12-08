@echo off
setlocal
cd /d "%~dp0"
title Optimizador de perfiles MK2
if not exist "%~dp0OptimizadorPerfilesMK2.exe" (
  echo Falta OptimizadorPerfilesMK2.exe. Extrae el ZIP completo o ejecuta Compilar.bat.
  pause
  exit /b 1
)
"%~dp0OptimizadorPerfilesMK2.exe" gui --project "%~dp0." --port 8766
if errorlevel 1 pause
