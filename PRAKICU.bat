@echo off
setlocal
REM Jalankan pipeline EKSTRAK.py dan POSISI.py secara portabel dari folder proyek ini

set "PROJEK_PATH=%~dp0"
if "%PROJEK_PATH:~-1%"=="\" set "PROJEK_PATH=%PROJEK_PATH:~0,-1%"

if exist "%PROJEK_PATH%\.venv\Scripts\python.exe" (
    set "PYTHON_EXE=%PROJEK_PATH%\.venv\Scripts\python.exe"
) else (
    set "PYTHON_EXE=python"
)

echo ================================
echo Menjalankan EKSTRAK.py ...
echo ================================
"%PYTHON_EXE%" "%PROJEK_PATH%\EKSTRAK.py"
if %ERRORLEVEL% NEQ 0 (
    echo EKSTRAK.py gagal dijalankan.
    pause
    exit /b %ERRORLEVEL%
)

echo.
echo ================================
echo Menjalankan POSISI.py ...
echo ================================
"%PYTHON_EXE%" "%PROJEK_PATH%\POSISI.py"
if %ERRORLEVEL% NEQ 0 (
    echo POSISI.py gagal dijalankan.
    pause
    exit /b %ERRORLEVEL%
)

echo.
echo Semua skrip selesai dijalankan. Output: "%PROJEK_PATH%\Prakiraan.png"
pause
