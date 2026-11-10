@echo off
REM One-click installer for yoraito-model-diff (Windows)
REM Usage: Download and double-click, or run from command prompt

echo ============================================
echo   yoraito-model-diff Installer
echo ============================================
echo.

REM Check for Python
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo Python not found. Please install Python 3.9+ from https://www.python.org/downloads/
    echo Make sure to check "Add Python to PATH" during installation.
    pause
    exit /b 1
)

set INSTALL_DIR=%USERPROFILE%\.yoraito-model-diff

echo Installing to: %INSTALL_DIR%
echo.

REM Create directory
if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"

REM Create virtual environment
python -m venv "%INSTALL_DIR%\venv"
if %errorlevel% neq 0 (
    echo Failed to create virtual environment.
    pause
    exit /b 1
)

REM Install package
"%INSTALL_DIR%\venv\Scripts\pip" install --upgrade pip
"%INSTALL_DIR%\venv\Scripts\pip" install yoraito-model-diff[all]
if %errorlevel% neq 0 (
    echo Failed to install package.
    pause
    exit /b 1
)

REM Create launcher scripts
echo @echo off > "%INSTALL_DIR%\yoraito-model-diff.bat"
echo "%INSTALL_DIR%\venv\Scripts\yoraito-model-diff" %%* >> "%INSTALL_DIR%\yoraito-model-diff.bat"

echo @echo off > "%INSTALL_DIR%\yoraito-model-diff-web.bat"
echo "%INSTALL_DIR%\venv\Scripts\yoraito-model-diff-web" %%* >> "%INSTALL_DIR%\yoraito-model-diff-web.bat"

REM Add to PATH
setx PATH "%PATH%;%INSTALL_DIR%" >nul 2>&1

echo.
echo ============================================
echo   Installation Complete!
echo ============================================
echo.
echo Usage:
echo   yoraito-model-diff a.xlsx b.xlsx          (CLI diff)
echo   yoraito-model-diff-web                     (Web app)
echo.
echo Restart your command prompt, then run:
echo   yoraito-model-diff-web
echo.
pause
