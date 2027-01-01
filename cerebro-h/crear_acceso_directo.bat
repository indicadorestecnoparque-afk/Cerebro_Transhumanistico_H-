@echo off
REM Crea en el Escritorio el acceso directo "Cerebro H+" (abre el aplicativo sin ventana negra).
REM Ejecutelo una sola vez. Si mueve la carpeta del proyecto, vuelva a ejecutarlo.
set "CARPETA=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$c=$env:CARPETA; $e=[Environment]::GetFolderPath('Desktop');" ^
  "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $e 'Cerebro H+.lnk'));" ^
  "$s.TargetPath=(Join-Path $env:SystemRoot 'System32\wscript.exe');" ^
  "$s.Arguments='\"'+(Join-Path $c 'Cerebro H+.vbs')+'\"';" ^
  "$s.WorkingDirectory=$c; $s.IconLocation=(Join-Path $c 'frontend\cerebro.ico');" ^
  "$s.Description='Cerebro H+ - Modulo de Vision'; $s.Save()"
if errorlevel 1 (
  echo No se pudo crear el acceso directo.
) else (
  echo Listo: en el Escritorio quedo el acceso directo "Cerebro H+".
)
pause
