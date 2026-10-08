@echo off
setlocal
cd /d "%~dp0"
title mtr-remove-logo-video

echo ======================================================
echo    MTR-REMOVE-LOGO-VIDEO
echo ======================================================
echo.

REM 1. Kiem tra Python
set "PY_CMD="
where python >nul 2>&1
if %ERRORLEVEL% EQU 0 set "PY_CMD=python"
if not defined PY_CMD (
    where py >nul 2>&1
    if %ERRORLEVEL% EQU 0 set "PY_CMD=py"
)

if not defined PY_CMD (
    echo [LOI] Khong tim thay Python tren may tinh cua ban!
    echo Vui long cai dat Python 3.10 tro len tai: https://www.python.org/downloads/
    echo Nho tich chon "Add Python to PATH" khi cai dat.
    pause
    exit /b 1
)

REM 2. Tao moi truong ao neu chua co
if not exist "venv\Scripts\activate.bat" (
    echo [1/3] Dang khoi tao moi truong ao Python venv...
    %PY_CMD% -m venv venv
)

if not exist "venv\Scripts\activate.bat" (
    echo [LOI] Khong the tao moi truong ao venv!
    pause
    exit /b 1
)

REM 3. Kich hoat moi truong ao
call "venv\Scripts\activate.bat"

REM 4. Cai dat thu vien phu thuoc
echo [2/3] Dang kiem tra va cai dat thu vien: PySide6, OpenCV, NumPy...
python -m pip install --upgrade pip >nul 2>&1
pip install -r requirements.txt
if %ERRORLEVEL% NEQ 0 (
    echo [LOI] Cai dat thu vien that bai! Vui long kiem tra ket noi mang.
    pause
    exit /b 1
)

REM 5. Khoi chay ung dung
echo [3/3] Dang khoi dong ung dung Video Logo Remover...
python main.py

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Ung dung da thoat voi ma loi: %ERRORLEVEL%
    pause
)
