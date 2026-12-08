@echo off
setlocal
cd /d "%~dp0"
set "MK2_CONFIG_HOME=%~dp0"
title Configurar ALAS y MSES para MK2
echo Configura las rutas de TU ordenador. Cierra antes la interfaz de MK2.
echo No se modifican ALAS, MSES ni la configuracion global de Windows.
echo.
powershell.exe -NoProfile -Command ^
  "$ErrorActionPreference='Stop';" ^
  "function AskPath([string]$value,[string]$label,[string]$hint) { if ([string]::IsNullOrWhiteSpace($value)) { if ($hint) { Write-Host ('Sugerencia: '+$hint) }; $value=Read-Host $label; if ([string]::IsNullOrWhiteSpace($value)) { $value=$hint } }; if ([string]::IsNullOrWhiteSpace($value)) { throw ('Falta la ruta: '+$label) }; return [IO.Path]::GetFullPath($value.Trim().Trim([char]34)) };" ^
  "try {" ^
  "$base=$env:MK2_CONFIG_HOME; $cfgPath=Join-Path $base 'config.json'; $cfg=Get-Content -Raw -LiteralPath $cfgPath -Encoding UTF8 | ConvertFrom-Json;" ^
  "$alas=AskPath $env:MK2_ALAS_EXE 'Ruta completa de ALAS.exe (o su carpeta)' ''; if (Test-Path -LiteralPath $alas -PathType Container) { $alas=Join-Path $alas 'ALAS.exe' }; if (-not (Test-Path -LiteralPath $alas -PathType Leaf)) { throw 'No se encuentra ALAS.exe en la ruta indicada' }; $install=Split-Path -Parent $alas;" ^
  "$mses=AskPath $env:MK2_MSES_DIR 'Carpeta de MSES que contiene mset.exe, mses.exe y mplot.exe' ''; foreach ($name in @('mset.exe','mses.exe','mplot.exe')) { if (-not (Test-Path -LiteralPath (Join-Path $mses $name) -PathType Leaf)) { throw ('Falta '+$name+' en la carpeta MSES') } };" ^
  "$catHint=Join-Path $install 'source\alas\crates\alas-geom\data\selig.txt'; $cat=$env:MK2_CATALOG_FILE; if ([string]::IsNullOrWhiteSpace($cat) -and (Test-Path -LiteralPath $catHint -PathType Leaf)) { $cat=$catHint }; $cat=AskPath $cat 'Ruta del catalogo selig.txt' $catHint; if (-not (Test-Path -LiteralPath $cat -PathType Leaf)) { throw 'No se encuentra el catalogo selig.txt' };" ^
  "$osHint=Join-Path $install 'assets\mses\osmapDP.dat'; $osmap=$env:MK2_OSMAP_FILE; if ([string]::IsNullOrWhiteSpace($osmap) -and (Test-Path -LiteralPath $osHint -PathType Leaf)) { $osmap=$osHint }; $osmap=AskPath $osmap 'Ruta de osmapDP.dat' $osHint; if (-not (Test-Path -LiteralPath $osmap -PathType Leaf)) { throw 'No se encuentra osmapDP.dat' };" ^
  "$paths=@{alas_exe=$alas;mses_dir=$mses;catalog_path=$cat;osmap_path=$osmap}; foreach ($key in $paths.Keys) { $cfg | Add-Member -NotePropertyName $key -NotePropertyValue $paths[$key] -Force }; $cfg | Add-Member -NotePropertyName resume_case -NotePropertyValue '' -Force;" ^
  "$backup=$cfgPath+'.antes_de_configurar_'+[DateTime]::Now.ToString('yyyyMMdd_HHmmss_fff')+'.bak'; Copy-Item -LiteralPath $cfgPath -Destination $backup; $utf8=New-Object Text.UTF8Encoding($false); [IO.File]::WriteAllText($cfgPath,($cfg | ConvertTo-Json -Depth 50),$utf8);" ^
  "foreach ($file in Get-ChildItem -LiteralPath (Join-Path $base 'examples') -Filter '*.json') { $example=Get-Content -Raw -LiteralPath $file.FullName -Encoding UTF8 | ConvertFrom-Json; foreach ($key in $paths.Keys) { $example | Add-Member -NotePropertyName $key -NotePropertyValue $paths[$key] -Force }; [IO.File]::WriteAllText($file.FullName,($example | ConvertTo-Json -Depth 50),$utf8) };" ^
  "Write-Host 'Rutas guardadas en config.json y en los ejemplos. No se inicia ninguna simulacion.'; & (Join-Path $base 'OptimizadorPerfilesMK2.exe') doctor --project (Join-Path $base '.'); if ($LASTEXITCODE -ne 0) { throw 'El diagnostico de MK2 ha detectado dependencias ausentes' };" ^
  "} catch { Write-Host ('ERROR: '+$_.Exception.Message) -ForegroundColor Red; exit 1 }"
set "MK2_CONFIG_RESULT=%ERRORLEVEL%"
echo.
if "%MK2_CONFIG_RESULT%"=="0" echo Preparacion terminada. Ejecuta Comprobar.bat y despues Iniciar.bat.
if not "%MK2_SETUP_QUIET%"=="1" pause
exit /b %MK2_CONFIG_RESULT%
