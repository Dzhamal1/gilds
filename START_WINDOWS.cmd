@echo off
setlocal
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0" || goto failed
if not exist wizard.py goto failed
where py >nul 2>nul
if errorlevel 1 (
  python wizard.py --part6 %*
) else (
  py -3 wizard.py --part6 %*
)
if errorlevel 1 goto failed
goto end
:failed
echo Installation stopped. Check Python 3.10+ and pilot-work-part06.
:end
pause
