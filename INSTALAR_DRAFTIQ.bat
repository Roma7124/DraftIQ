@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 exit /b 1
where py >nul 2>nul
if errorlevel 1 goto no_python
py -3.11 -B setup_local.py install
set "DRAFTIQ_STATUS=%errorlevel%"
popd
exit /b %DRAFTIQ_STATUS%
:no_python
echo Falta Python 3.11 con el lanzador py.
popd
exit /b 1
