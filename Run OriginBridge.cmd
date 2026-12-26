@echo off
cd /d "%~dp0"
echo Starting OriginBridge - Open UAE CEPA Origin ^& Local Sourcing Agent...
echo Open http://127.0.0.1:8890 in your browser. Press Ctrl+C to stop.
start "" http://127.0.0.1:8890
".\.venv\Scripts\python.exe" -m uvicorn cepa.web_app:app --host 127.0.0.1 --port 8890
