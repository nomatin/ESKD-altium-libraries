@echo off
cd /d "%~dp0"
where py.exe >nul 2>nul
if %errorlevel%==0 (
  py -3 preview.py --root .
) else (
  python preview.py --root .
)
pause
