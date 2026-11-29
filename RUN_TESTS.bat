@echo off
rem Double-click to test this folder: pytest, frontend typecheck, then a real boot + browser check.
cd /d "%~dp0"
set "PYBAT=%~dp0..\..\tools\py.bat"
if exist "%~dp0tools\py.bat" set "PYBAT=%~dp0tools\py.bat"
if not exist "%PYBAT%" (
  echo This folder has to stay inside the DealersFlow project folder ^(tools\py.bat not found^).
  pause
  exit /b 1
)
call "%PYBAT%" run_project.py test %*
set CODE=%ERRORLEVEL%
echo %CMDCMDLINE% | "%SystemRoot%\System32\find.exe" /i "%~nx0" >nul && pause
exit /b %CODE%
