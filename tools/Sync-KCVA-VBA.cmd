@echo off
setlocal EnableExtensions
rem Synchronises the VBA of a workbook with this clean checkout:
rem tools\Sync-KCVA-VBA.ps1 refuses a wrong or open workbook, keeps a copy
rem until it succeeds and writes its record beside the workbook.
rem Arguments are passed on, for example -WorkbookPath build\K-CVA_Prototype-1a2b3c4.xlsm.
set "SCRIPT=%~dp0Sync-KCVA-VBA.ps1"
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
    echo PASS: the workbook is synchronised, or already was. The record is beside it.
) else if "%RC%"=="2" (
    echo REFUSED: nothing was changed. The reason is above.
) else (
    echo NOT PASSED: exit code %RC%. The workbook is as it was; send the output above as it is.
)
echo.
pause
exit /b %RC%
