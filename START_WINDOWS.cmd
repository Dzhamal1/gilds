@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
if not exist "%~dp0tools\bootstrap\bootstrap_windows.ps1" (
  echo Incomplete package. Extract all files before starting.
  pause
  exit /b 1
)
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\bootstrap\bootstrap_windows.ps1" %*
set "rc=%ERRORLEVEL%"
if not "%rc%"=="0" (
  if exist "documents\guides\START_LOCAL_TEST.md" (
    echo Start stopped. See the message above and documents\guides\START_LOCAL_TEST.md.
  ) else (
    echo Start stopped. See the message above and README.md.
  )
)
if not "%rc%"=="0" if not "%GUILD_NO_PAUSE%"=="1" pause
exit /b %rc%
