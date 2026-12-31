@echo off
rem Builds Remixer on Windows. Double-click it, or run it from a terminal.
rem The results land in packaging\made\output:
rem   Remixer-x.y.z-Portable.zip   always
rem   Remixer-x.y.z-Setup.exe      only if Inno Setup 6.6 or newer is installed
setlocal
cd /d "%~dp0packaging"

set "PYTHON=python"
py -3 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PYTHON=py -3"
%PYTHON% -c "import sys, tkinter; sys.exit(sys.version_info < (3, 10) or sys.maxsize < 2**32)"
if errorlevel 1 (
    echo.
    echo This needs a 64-bit Python 3.10 or newer, from https://www.python.org/downloads/
    goto failed
)

echo [1/4] Getting the packages
if not exist build-env\Scripts\python.exe %PYTHON% -m venv build-env
if errorlevel 1 goto failed
set "PYTHON=build-env\Scripts\python.exe"
%PYTHON% -m pip install --quiet --disable-pip-version-check -r ..\requirements.txt pyinstaller
if errorlevel 1 goto failed

echo [2/4] Making the icon and licence list
if exist made rmdir /s /q made
mkdir made\output
%PYTHON% prepare.py
if errorlevel 1 goto failed

echo [3/4] Building Remixer.exe (this takes a few minutes)
%PYTHON% -m PyInstaller --noconfirm --clean --log-level WARN --distpath made\dist --workpath made\work remixer.spec
if errorlevel 1 goto failed
for /f "tokens=3" %%v in (made\version.iss) do set "VERSION=%%~v"
pushd made\dist
..\..\%PYTHON% -m zipfile -c "..\output\Remixer-%VERSION%-Portable.zip" Remixer
if errorlevel 1 goto failed
popd

echo [4/4] Building the installer
set "ISCC="
for %%p in ("%LOCALAPPDATA%\Programs\Inno Setup 7" "%ProgramFiles%\Inno Setup 7" "%ProgramFiles(x86)%\Inno Setup 7" "%LOCALAPPDATA%\Programs\Inno Setup 6" "%ProgramFiles%\Inno Setup 6" "%ProgramFiles(x86)%\Inno Setup 6") do if not defined ISCC if exist "%%~p\ISCC.exe" set "ISCC=%%~p\ISCC.exe"
if not defined ISCC (
    echo Skipped, because Inno Setup isn't installed. The portable version is ready.
    goto done
)
"%ISCC%" /Q remixer.iss
if errorlevel 1 goto failed

:done
echo.
echo Done. Look in packaging\made\output
if not defined CI pause
exit /b 0

:failed
echo.
echo The build stopped. The message above says why.
if not defined CI pause
exit /b 1
