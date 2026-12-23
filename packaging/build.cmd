@echo off
rem Bouwt de losstaande .exe en verpakt die in een Inno Setup installer.
rem Vereist: PyInstaller in dezelfde Python-omgeving als PySide6, en Inno Setup 6.
setlocal enabledelayedexpansion

set "ROOT=%~dp0.."
pushd "%ROOT%" || exit /b 1

set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

echo [1/4] Versie bepalen
if not exist "build" mkdir "build"
set "VERSION_FILE=%CD%\build\vdm_version.txt"
"%PY%" -c "import virtual_desktops; print(virtual_desktops.APP_VERSION)" > "%VERSION_FILE%" || (popd & exit /b 1)
set "APP_VERSION="
set /p APP_VERSION=<"%VERSION_FILE%"
del "%VERSION_FILE%" >nul 2>&1
if not defined APP_VERSION (
    echo     kon APP_VERSION niet lezen uit virtual_desktops.py
    popd & exit /b 1
)
echo     %APP_VERSION%
"%PY%" version_guard.py check || (popd & exit /b 1)

echo [2/4] Icoon genereren
"%PY%" packaging\make_icon.py || (popd & exit /b 1)

echo [3/4] PyInstaller
"%PY%" -m PyInstaller --noconfirm --distpath dist --workpath build packaging\VirtueleDesktops.spec || (popd & exit /b 1)

echo [4/4] Inno Setup
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
    echo     ISCC.exe niet gevonden; installeer Inno Setup 6.
    popd & exit /b 1
)
"%ISCC%" /DMyAppVersion=%APP_VERSION% "packaging\VirtueleDesktops.iss" || (popd & exit /b 1)
"%PY%" version_guard.py record || (popd & exit /b 1)

echo.
echo Klaar: dist\installer\VirtueleDesktops-%APP_VERSION%-setup.exe
popd
endlocal
