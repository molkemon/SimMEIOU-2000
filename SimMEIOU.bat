@echo off
rem Starts SimMEIOU 2000 on Windows. A release brings its own Python (python\). A git clone uses the installed Python 3.11 or newer.
rem With options (SimMEIOU.bat --help) it stays in this console, without them only the program's own window is shown.
setlocal DisableDelayedExpansion
set "PYTHONHOME="
set "PYTHONPATH="
set "NoDefaultCurrentDirectoryInExePath=1"
set "HERE=%~dp0"
if not exist "%HERE%launcher\__main__.py" goto unpack
if not exist "%HERE%release.json" goto clone

if not exist "%HERE%python\pythonw.exe" goto unpack
if not "%~1"=="" goto console
start "" "%HERE%python\pythonw.exe" -I -B "%HERE%launcher\__main__.py"
exit /b 0
:console
"%HERE%python\python.exe" -I -B "%HERE%launcher\__main__.py" %*
exit /b %errorlevel%

:clone
set "TEST=import sys; sys.exit(sys.version_info < (3, 11))"
if not defined SIMLAB_PYTHON goto launcher
"%SIMLAB_PYTHON%" -c "%TEST%" >nul 2>nul && (set "PY="%SIMLAB_PYTHON%"" & goto found)
:launcher
for %%V in (3 3.14 3.13 3.12 3.11) do (
    py -%%V -c "%TEST%" >nul 2>nul && (set "PY=py -%%V" & goto found)
)
python -c "%TEST%" >nul 2>nul && (set "PY=python" & goto found)
echo.
echo SimMEIOU 2000 needs Python 3.11 or newer to run from a git clone.
echo   Get it from https://www.python.org/downloads/ and start this file again,
echo   or use the release download, which brings its own Python.
echo.
pause
exit /b 1
:found
%PY% -I "%HERE%launcher\__main__.py" %*
set "CODE=%errorlevel%"
if not "%CODE%"=="0" if "%~1"=="" pause
exit /b %CODE%

:unpack
echo.
echo Some files of SimMEIOU 2000 are missing.
echo   If you opened this file inside the zip: unpack the whole zip into a folder first
echo   (right-click the zip, "Extract All..."), then start SimMEIOU.bat from there.
echo   Otherwise a virus scanner may have removed something: unpack the zip again.
echo.
pause
exit /b 1
