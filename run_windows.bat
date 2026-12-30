@echo off
title SafeSite Launcher
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [SafeSite] Creating virtual environment...
    python -m venv .venv
)

echo [SafeSite] Checking required packages...
".venv\Scripts\python.exe" -c "import fastapi, uvicorn, streamlit, dotenv; import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('python_multipart') or importlib.util.find_spec('multipart') else 1)" >nul 2>&1
if errorlevel 1 (
    echo [SafeSite] Installing missing web dependencies...
    ".venv\Scripts\python.exe" -m pip install fastapi uvicorn python-multipart streamlit python-dotenv
)

echo [SafeSite] Starting FastAPI backend on http://localhost:8000 ...
start "SafeSite Backend (FastAPI)" cmd /k "cd /d ""%~dp0"" && "".venv\Scripts\uvicorn.exe"" src.api:app --host 0.0.0.0 --port 8000 --reload"

timeout /t 2 /nobreak >nul

echo [SafeSite] Starting Streamlit UI on http://localhost:8501 ...
start "SafeSite Frontend (Streamlit)" cmd /k "cd /d ""%~dp0"" && "".venv\Scripts\streamlit.exe"" run src\app.py"

echo.
echo [SafeSite] Both windows opened. Access the app at http://localhost:8501
