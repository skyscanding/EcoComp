@echo off
chcp 65001 >nul
echo.
echo ============================================================
echo   eco_toolbox v2 — Build & Packaging
echo ============================================================
echo.
echo   1. Install dependencies + Build .exe
echo   2. Quick build (skip install)
echo   3. Clean build artifacts
echo   4. Run development server
echo.
set /p choice="  Select [1-4]: "

if "%choice%"=="1" (
    python build_exe.py
) else if "%choice%"=="2" (
    python build_exe.py --quick
) else if "%choice%"=="3" (
    python build_exe.py --clean
) else if "%choice%"=="4" (
    python run.py
) else (
    echo Invalid choice.
)
pause
