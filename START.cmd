@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "RUN=python"
python -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if errorlevel 1 set "RUN=py -3"
%RUN% -m unittest discover -s tests
if errorlevel 1 goto failed
if /i "%~1"=="--test" (
  %RUN% -m scopelock demo
) else (
  %RUN% -m scopelock demo --open
)
if errorlevel 1 goto failed
popd
if /i not "%~1"=="--test" pause
exit /b 0
:failed
echo Check Python 3.10 or newer and the error above.
popd
if /i not "%~1"=="--test" pause
exit /b 1
