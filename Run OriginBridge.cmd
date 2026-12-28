@echo off
setlocal
cd /d "%~dp0"
echo OriginBridge   /   Shipment review
set PYTHONDONTWRITEBYTECODE=1
if not exist ".venv\Scripts\python.exe" (
  echo First start sets up a local Python 3.11 environment and downloads the locked packages.
  py -3.11 -m venv .venv || goto failed
)
".venv\Scripts\python.exe" -c "import uvicorn, cepa.web_app" >nul 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto failed
)
".venv\Scripts\python.exe" tools\launch.py %*
if errorlevel 1 goto failed
exit /b 0

:failed
echo Please check the messages above and the Python 3.11 instructions in README.md.
pause
exit /b 1
