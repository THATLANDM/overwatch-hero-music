@echo off
rem ===================================================================
rem  OW Hero Music Player - launcher
rem  (English messages on purpose: cmd.exe mangles non-ASCII batch files)
rem ===================================================================
setlocal
cd /d "%~dp0"
title OW Hero Music Player

rem ---------- 1. locate python.exe ----------
set "PYEXE="
set "PYWEXE="
for %%I in (python.exe) do set "PYEXE=%%~$PATH:I"

if not defined PYEXE (
    rem no python on PATH: ask the py launcher where it actually lives
    for /f "delims=" %%I in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PYEXE=%%I"
)

if not defined PYEXE (
    echo.
    echo  [!] Python not found.
    echo      Please install Python 3.9 or newer:
    echo        https://www.python.org/downloads/
    echo      Remember to tick "Add Python to PATH" during setup.
    echo.
    pause
    exit /b 1
)

rem ---------- 2. pythonw.exe sits next to python.exe ----------
for %%I in ("%PYEXE%") do set "PYDIR=%%~dpI"
if exist "%PYDIR%pythonw.exe" set "PYWEXE=%PYDIR%pythonw.exe"

rem ---------- 3. numpy (only needed for hero detection) ----------
"%PYEXE%" -c "import numpy" >nul 2>nul
if errorlevel 1 (
    echo  [*] First run: installing numpy for hero detection ...
    "%PYEXE%" -m pip install numpy
)

if not exist "music" mkdir "music"
if not exist "templates" mkdir "templates"

rem ---------- 4. quick sanity check so failures stay visible ----------
"%PYEXE%" -c "import main" 2>"%~dp0startup_error.log"
if errorlevel 1 (
    echo.
    echo  [!] Failed to start. Details:
    echo  ---------------------------------------------
    type "%~dp0startup_error.log"
    echo  ---------------------------------------------
    echo.
    pause
    exit /b 1
)
del "%~dp0startup_error.log" >nul 2>nul

rem ---------- 5. launch ----------
if defined PYWEXE (
    start "" "%PYWEXE%" "%~dp0main.py"
) else (
    start "" "%PYEXE%" "%~dp0main.py"
)

echo  [*] Started. You can close this window.
exit /b 0
