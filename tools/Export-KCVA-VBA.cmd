@echo off
setlocal EnableExtensions
rem Exports the VBA of a workbook and reports how it differs from this checkout:
rem tools\Export-KCVA-VBA.ps1 opens it read-only; with -WriteSource it writes
rem the changed components into the source tree.
rem Arguments are passed on, for example -WorkbookPath build\K-CVA_Prototype-1a2b3c4.xlsm.
set "SCRIPT=%~dp0Export-KCVA-VBA.ps1"
if not exist "%SCRIPT%" (
    echo ERROR: PowerShell script not found:
    echo   %SCRIPT%
    pause
    exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%" %*
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
    echo PASS: the workbook matches the commit, or its changes were written.
) else if "%RC%"=="2" (
    echo REFUSED: nothing was exported or written. The reason is above.
) else (
    echo DRIFT or NOT PASSED: exit code %RC%. The report is above.
)
echo.
pause
exit /b %RC%
