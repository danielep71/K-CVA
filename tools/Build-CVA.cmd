@echo off
setlocal EnableExtensions
rem Double-click to build the prototype workbook from this checkout:
rem tools\Build-CVA.ps1 refuses a checkout with local changes, builds
rem build\K-CVA_Prototype-<sha7>.xlsm and writes its record beside it.
rem Arguments are passed on, for example -Destination C:\Work\K-CVA.xlsm.
set "SCRIPT=%~dp0Build-CVA.ps1"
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
    echo PASS: the workbook is built and its record is written beside it.
) else if "%RC%"=="2" (
    echo REFUSED: nothing was built. The reason is above.
) else (
    echo NOT PASSED: exit code %RC%. Send the output above as it is.
)
echo.
pause
exit /b %RC%
