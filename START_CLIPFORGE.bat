@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo  ClipForge AI - local startup
echo ============================================

where python >nul 2>&1
if errorlevel 1 goto no_python

where node >nul 2>&1
if errorlevel 1 goto no_node

if not exist ".venv\Scripts\python.exe" goto make_venv
goto after_venv

:make_venv
echo Creating virtual environment...
python -m venv .venv --system-site-packages
if errorlevel 1 goto fail_venv
goto after_venv

:fail_venv
echo [ERROR] Could not create the virtual environment.
pause
exit /b 1

:no_python
echo [ERROR] Python was not found on PATH.
echo Install Python 3.10+ from https://www.python.org/downloads/ and try again.
pause
exit /b 1

:no_node
echo [ERROR] Node.js was not found on PATH.
echo Install Node.js LTS from https://nodejs.org/ and try again.
pause
exit /b 1

:after_venv

.venv\Scripts\python -c "import fastapi" >nul 2>&1
if errorlevel 1 goto install_deps
goto after_deps

:install_deps
echo Installing Python dependencies (first run)...
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt
if errorlevel 1 goto fail_deps
goto after_deps

:fail_deps
echo [ERROR] Dependency installation failed.
pause
exit /b 1

:after_deps

if not exist "frontend\node_modules\next" goto install_fe
goto after_fe

:install_fe
echo Installing frontend dependencies (first run)...
cd frontend
call npm install
if errorlevel 1 goto fail_fe
cd ..
goto after_fe

:fail_fe
cd ..
echo [ERROR] Frontend dependency installation failed.
pause
exit /b 1

:after_fe

echo Starting backend on http://localhost:8000 ...
start "ClipForge Backend" cmd /k "cd /d %~dp0 && .venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"

echo Waiting for backend to become ready...
ping -n 5 127.0.0.1 >nul

echo Starting frontend on http://localhost:3000 ...
start "ClipForge Frontend" cmd /k "cd /d %~dp0\frontend && npm run dev"

echo Waiting for frontend to become ready...
ping -n 7 127.0.0.1 >nul

echo Opening browser...
start "" "http://localhost:3000"

echo.
echo ClipForge AI is starting. Keep the two terminal windows open.
echo Close them to stop the app.
echo.
pause