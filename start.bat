@echo off
setlocal
cd /d "%~dp0"
where node >nul 2>nul
if errorlevel 1 if exist ".tools\node\bin\npm.cmd" set "PATH=%CD%\.tools\node\bin;%PATH%"
if defined PYTHON (
  "%PYTHON%" scripts\start.py %*
  exit /b
)
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if not errorlevel 1 (
  py -3 scripts\start.py %*
  exit /b
)
python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if not errorlevel 1 (
  python scripts\start.py %*
  exit /b
)
if exist ".tools\python-full\tools\python.exe" (
  ".tools\python-full\tools\python.exe" scripts\start.py %*
  exit /b
)
echo Python 3.11 or newer is required. Set PYTHON to a compatible executable. >&2
exit /b 1
