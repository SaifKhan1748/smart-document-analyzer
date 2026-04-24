@echo off
:: ============================================================
::  run.bat  –  Smart Document Analyzer  (Windows launcher)
::
::  Double-click this file  OR  run from Command Prompt:
::
::    run.bat                   (normal launch)
::    run.bat --docker          (Docker Compose)
::    run.bat --reset           (wipe data and restart)
::    run.bat --check           (check deps only)
::    run.bat --port=8502       (custom port)
::
::  This batch file simply invokes run.ps1 via PowerShell
::  so all real logic lives in one place.
:: ============================================================

:: Change to the project root (one level above the scripts\ folder)
cd /d "%~dp0\.."

echo.
echo ==================================================
echo   Smart Document Analyzer  -  Windows Launcher
echo ==================================================
echo.

:: ── Check PowerShell is available ────────────────────────────────────────────
where powershell >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [X] PowerShell not found.
    echo     Install PowerShell from https://aka.ms/powershell
    pause
    exit /b 1
)

:: ── Determine if the user passed any flags to forward ────────────────────────
set "PS_ARGS="

:: Map bat-style --flags to PowerShell -Switch format
for %%A in (%*) do (
    if "%%A"=="--docker" set "PS_ARGS=%PS_ARGS% -Docker"
    if "%%A"=="--reset"  set "PS_ARGS=%PS_ARGS% -Reset"
    if "%%A"=="--check"  set "PS_ARGS=%PS_ARGS% -Check"
)

:: Handle --port=NNNN  (extract the number and pass as -Port NNNN)
for %%A in (%*) do (
    echo %%A | findstr /r "^--port=" >nul 2>&1
    if not errorlevel 1 (
        for /f "tokens=2 delims==" %%B in ("%%A") do (
            set "PS_ARGS=%PS_ARGS% -Port %%B"
        )
    )
)

:: ── Run the PowerShell script ─────────────────────────────────────────────────
::  -ExecutionPolicy Bypass  ensures the script runs even if the system policy
::  is Restricted (common on corporate machines / fresh Windows installs).
::  The user's persistent policy is NOT changed.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" %PS_ARGS%

if %ERRORLEVEL% neq 0 (
    echo.
    echo [!] The script exited with an error.  See messages above.
    echo     If you see "execution of scripts is disabled", run this once
    echo     in PowerShell as Administrator:
    echo.
    echo       Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
    echo.
    pause
    exit /b %ERRORLEVEL%
)

exit /b 0
