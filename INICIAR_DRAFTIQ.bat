@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 exit /b 1
if not exist ".venv\Scripts\python.exe" goto not_installed
".venv\Scripts\python.exe" -B setup_local.py start
set "DRAFTIQ_STATUS=%errorlevel%"
popd
exit /b %DRAFTIQ_STATUS%
:not_installed
echo Ejecuta INSTALAR_DRAFTIQ.bat antes de iniciar.
popd
exit /b 1
