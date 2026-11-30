@echo off
rem N25 FOTA GUI launcher (trace every step to %TEMP%\fota_bat_trace.log)
setlocal EnableExtensions
set "LG=%TEMP%\fota_bat_trace.log"

echo === FOTA GUI bat start %DATE% %TIME% === > "%LG%"
cd /d "%~dp0"
echo cwd=%CD% >> "%LG%"

set "PY="
py -3 -c "import sys" >> "%LG%" 2>&1
if errorlevel 1 goto try_python
set "PY=py -3"
echo py-check ok >> "%LG%"
goto check_dnd

:try_python
echo py -3 failed, trying python ... >> "%LG%"
python -c "import sys" >> "%LG%" 2>&1
if errorlevel 1 goto no_python
set "PY=python"
echo python-check ok >> "%LG%"
goto check_dnd

:no_python
echo [ERROR] Python not found. Install Python 3.x from python.org. >> "%LG%"
echo.
echo [ERROR] Python not found. Please install Python 3.x (check tcl/tk and IDLE).
echo Log saved to: %LG%
pause
exit /b 1

:check_dnd
%PY% -c "import tkinterdnd2" >> "%LG%" 2>&1
if errorlevel 1 (
  echo tkinterdnd2 missing, pip install ... >> "%LG%"
  %PY% -m pip install tkinterdnd2 >> "%LG%" 2>&1
)

echo launching gui with: %PY% >> "%LG%"
start "FOTA GUI" /min %PY% "fota_gui.py"
echo gui launched in background >> "%LG%"

