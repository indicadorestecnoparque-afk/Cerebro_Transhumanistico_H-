@echo off
REM Cerebro H+ - arranque
REM   Doble clic en este archivo   -> MODO NORMAL (ventana negra minimizada, para ver el registro)
REM   iniciar.bat dev              -> MODO DESARROLLO (se reinicia solo al cambiar el codigo; mas lento)
REM   Acceso directo "Cerebro H+"  -> MODO APLICACION (sin ventana negra; lo usa "Cerebro H+.vbs")
set "MODO=%~1"
if "%MODO%"=="" (
  start "Cerebro H+ - servidor" /min "%~f0" normal
  exit /b
)
cd /d "%~dp0backend"

REM Presentacion: Chrome en modo aplicacion abre la pantalla de inicio desde el disco
set "INICIO=%~dp0frontend\inicio.html"
set "INICIO=%INICIO:\=/%"
start "" chrome --app="file:///%INICIO%" --window-size=1366,800

REM Entorno virtual: una sola revision rapida; solo si falla algo se repara o se instala
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" "%PY%" -c "import fastapi, uvicorn, httpx, PIL, onnxruntime, numpy" >nul 2>&1 && goto entorno_listo
if exist "%PY%" (
  "%PY%" -c "import fastapi, uvicorn, httpx, PIL" >nul 2>&1
  if errorlevel 1 rmdir /s /q .venv
)
if not exist "%PY%" (
  echo Creando entorno virtual...
  python -m venv .venv
  "%PY%" -m pip install --upgrade pip
)
echo Instalando las librerias del aplicativo. La primera vez puede tardar unos minutos...
"%PY%" -m pip install -r requirements.txt
:entorno_listo
if not exist ".env" copy ".env.ejemplo" ".env" >nul

if "%MODO%"=="app" (
  REM Sin ventana: se apaga solo al cerrar la ventana del aplicativo. Registro en data\registros\
  "%PY%" ejecutar.py
  exit /b
)

if "%MODO%"=="dev" (
  echo Cerebro H+ en MODO DESARROLLO. Para detener: cierre esta ventana o presione Ctrl+C
  "%PY%" -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --timeout-graceful-shutdown 2 --no-use-colors
  pause
  exit /b
)

echo Cerebro H+ en ejecucion. Para detener: cierre esta ventana o presione Ctrl+C
echo Este registro tambien se guarda en data\registros\registro_AAAA-MM-DD.log
"%PY%" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --timeout-graceful-shutdown 2 --no-use-colors
pause
