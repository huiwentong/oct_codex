@echo off
setlocal
set "PYTHONDONTWRITEBYTECODE=1"
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
if /i "%~1"=="-Check" goto check
if /i "%~1"=="-AppRoot" set "OCT_CODEX_APP_ROOT=%~2"
if defined REZ_OCT_CODEX_VERSION goto ready
where rez-env.exe >nul 2>nul
if errorlevel 1 (
    echo Rez is required: python-3.10 PySide6 requests oct
    pause
    exit /b 1
)
start "" /min rez-env.exe --no-pkg-cache python-3.10 PySide6 requests oct -- pythonw.exe -B "%~dp0..\scripts\launcher.py"
exit /b
:ready
start "" pythonw.exe -B "%~dp0..\scripts\launcher.py"
exit /b
:check
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\scripts\Start-Codex.ps1" %*
exit /b %errorlevel%
