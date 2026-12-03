@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Multi-Lung Disease Detection

echo ==============================================================
echo   MULTI-LUNG DISEASE DETECTION  -  AI-Powered CT Scan Analysis
echo ==============================================================
echo.

REM ---------- 1. Python ----------
set "PY="
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
    where python >nul 2>nul
    if not errorlevel 1 set "PY=python"
)
if not defined PY goto :nopython

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
if errorlevel 1 goto :oldpython
for /f "delims=" %%V in ('%PY% --version') do echo [OK] Found %%V
echo [OK] Node.js is not required (the website is served by the Flask backend).

REM ---------- 2. Model file ----------
if not exist "models\best_model.pth" (
    echo [WARNING] models\best_model.pth was not found.
    echo           Copy your trained checkpoint there, or set MODEL_PATH in .env
    echo           The website will still open but analysis will be disabled.
)

REM ---------- 3. Virtual environment ----------
if not exist ".venv\Scripts\python.exe" (
    echo [..] Creating virtual environment in .venv ^(first run only^)...
    %PY% -m venv .venv
    if errorlevel 1 goto :venvfail
)
set "VPY=%~dp0.venv\Scripts\python.exe"

REM ---------- 4. Dependencies ----------
"%VPY%" backend\check_env.py >nul 2>nul
if errorlevel 1 (
    echo [..] Installing required packages ^(first run can take several minutes; PyTorch is large^)...
    "%VPY%" -m pip install --upgrade pip
    "%VPY%" -m pip install -r backend\requirements.txt
    if errorlevel 1 goto :pipfail
    "%VPY%" backend\check_env.py
    if errorlevel 1 goto :pipfail
)
echo [OK] All Python packages are installed.

REM ---------- 5. Port (read from .env if present) ----------
set "PORT=5000"
if exist ".env" (
    for /f "usebackq tokens=1,* delims==" %%A in (".env") do (
        if /i "%%A"=="PORT" set "PORT=%%B"
    )
)

REM ---------- 6. Start ----------
echo.
echo [..] Starting the application on http://127.0.0.1:%PORT%
echo      The browser opens automatically. Keep this window open. Press Ctrl+C to stop.
echo.
start "" /b cmd /c "ping -n 8 127.0.0.1 >nul & start "" http://127.0.0.1:%PORT%"
"%VPY%" backend\app.py
echo.
echo The application has stopped.
pause
exit /b 0

:nopython
echo [ERROR] Python was not found.
echo         Install Python 3.9 - 3.12 from https://www.python.org/downloads/
echo         and tick "Add python.exe to PATH" in the installer, then run this file again.
pause
exit /b 1

:oldpython
echo [ERROR] Python 3.9 or newer is required.
pause
exit /b 1

:venvfail
echo [ERROR] Could not create the virtual environment.
pause
exit /b 1

:pipfail
echo [ERROR] Package installation failed. Check your internet connection and read the messages above.
echo         Manual alternative:  .venv\Scripts\python.exe -m pip install -r backend\requirements.txt
pause
exit /b 1
