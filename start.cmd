@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  where py >NUL 2>&1
  if errorlevel 1 (
    python -m venv .venv || exit /b 1
  ) else (
    py -3.12 -m venv .venv || exit /b 1
  )
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || exit /b 1
)
if not exist "web\out\index.html" (
  pushd web
  call npm.cmd ci || exit /b 1
  call npm.cmd run build || exit /b 1
  popd
)
".venv\Scripts\python.exe" -m autopilot.launcher %*
