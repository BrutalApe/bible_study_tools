@echo off
rem Starts the Qt version of Bible Study. Double-click this file.
rem It checks that Python and PySide6 (Qt for Python) are ready, offers to
rem install PySide6 if it isn't, then starts the program without a console
rem window. Errors after start-up go to error_log.txt.
rem   "Start Bible Study (Qt).bat" --check   only does the checks.

title Bible Study (Qt)
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    echo Bible Study needs Python, which isn't installed ^(or isn't on this PC's path^).
    echo.
    echo  1. Download Python from https://www.python.org/downloads/
    echo  2. Run the installer, and tick "Add python.exe to PATH" if it's offered.
    echo  3. Double-click this file again.
    goto :fail
)

py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
if errorlevel 1 (
    echo Bible Study needs Python 3.9 or newer. This PC has:
    py -3 --version
    echo Download a newer one from https://www.python.org/downloads/
    goto :fail
)

py -3 -c "import PySide6.QtWidgets" >nul 2>nul
if errorlevel 1 (
    echo The Qt version needs PySide6 ^(Qt for Python^), which isn't installed.
    echo It's about 80 MB, from the Python Package Index:
    echo     py -3 -m pip install --user PySide6-Essentials
    echo.
    choice /m "Install it now"
    if errorlevel 2 goto :fail
    py -3 -m pip install --user PySide6-Essentials
    if errorlevel 1 (
        echo.
        echo Installing PySide6 didn't work. The error is shown above.
        goto :fail
    )
)

rem Load the program once with a console, so a start-up error stays readable.
py -3 -c "import bible_study_qt"
if errorlevel 1 (
    echo.
    echo Bible Study couldn't start. The error is shown above.
    goto :fail
)

if /i "%~1"=="--check" (
    echo All checks passed.
    exit /b 0
)

start "" pyw -3 bible_study_qt.py
exit /b 0

:fail
echo.
pause
exit /b 1
