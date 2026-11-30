@echo off
REM Builds a standalone Windows executable with PyInstaller (options in tools\build.py)
REM Usage: build.bat

setlocal

if exist ".venv\Scripts\python.exe" (
    set PYTHON=.venv\Scripts\python.exe
) else (
    set PYTHON=python
)

echo =^> Installing dependencies...
%PYTHON% -m pip install -q -r requirements.txt pyinstaller
if errorlevel 1 (
    echo ERROR: dependency installation failed.
    pause & exit /b 1
)

REM Generates icon.ico if missing
if not exist "assets\icon.ico" (
    echo =^> Generating assets\icon.ico...
    %PYTHON% tools\generate_ico.py
)

echo =^> Building the Windows executable...
REM options in tools\build.py, shared with build.sh
%PYTHON% tools\build.py

if errorlevel 1 (
    echo ERROR: build failed.
    pause & exit /b 1
)

echo.
echo =^> Executable generated: dist\windows\VentoyIsoUpdater.exe
echo.
echo     Available packages:
echo     package_zip_win.bat          -^> dist\windows\*-portable.zip
echo     package_installer_win.bat    -^> dist\windows\*-setup.exe
pause
