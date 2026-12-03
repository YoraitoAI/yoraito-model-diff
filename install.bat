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
    echo Python not found. Please install Python 3.11+ from https://www.python.org/downloads/
    echo Make sure to check "Add Python to PATH" during installation.
    pause
    exit /b 1
)
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if %errorlevel% neq 0 (
    echo Python 3.11 or newer is required.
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
REM Not on PyPI yet: install the source archive of the main branch (no git needed).
"%INSTALL_DIR%\venv\Scripts\pip" install "yoraito-model-diff[all] @ https://github.com/YoraitoAI/yoraito-model-diff/archive/refs/heads/main.zip"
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

REM Add to the USER path only. (setx PATH "%PATH%;..." copies the machine PATH into the
REM user PATH and silently truncates it at 1024 characters, which can break other tools.)
powershell -NoProfile -Command "$u=[Environment]::GetEnvironmentVariable('Path','User'); if (($u -split ';') -notcontains '%INSTALL_DIR%') { [Environment]::SetEnvironmentVariable('Path', ($u.TrimEnd(';') + ';%INSTALL_DIR%'), 'User') }"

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
