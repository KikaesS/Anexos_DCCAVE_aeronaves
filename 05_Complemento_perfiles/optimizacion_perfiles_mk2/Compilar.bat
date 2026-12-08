@echo off
setlocal
cd /d "%~dp0"
set "OPT_CARGO=%USERPROFILE%\.cargo\bin\cargo.exe"
if not exist "%OPT_CARGO%" (
  echo No se encontro Cargo. Instala Rust desde https://rust-lang.org/tools/install/
  exit /b 1
)
"%OPT_CARGO%" build --release --locked
if errorlevel 1 exit /b 1
copy /y "%~dp0target\release\optimizador-perfiles-mk2.exe" "%~dp0OptimizadorPerfilesMK2.exe" >nul
echo Ejecutable actualizado: OptimizadorPerfilesMK2.exe
