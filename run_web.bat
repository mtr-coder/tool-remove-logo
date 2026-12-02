@echo off
setlocal
cd /d "%~dp0"
title mtr-remove-logo-video (Web Mode)

echo ======================================================
echo    MTR-REMOVE-LOGO-VIDEO - WEB STREAMLIT
echo ======================================================
echo.

if exist "venv\Scripts\activate.bat" (
    venv\Scripts\python.exe --version >nul 2>&1
    if errorlevel 1 (
        echo [!] Moi truong ao venv bi loi duong dan Python. Vui long chay run.bat de tu dong khoi phuc venv.
        pause
        exit /b 1
    )
    call "venv\Scripts\activate.bat"
)

python -c "import streamlit" >nul 2>&1
if errorlevel 1 (
    echo [*] Dang cai dat thu vien Streamlit... Vui long doi khoang 1 phut...
    python -m pip install -r requirements.txt
)

echo [*] Dang khoi dong server Streamlit tren trinh duyet...
python -m streamlit run app.py

if errorlevel 1 (
    echo.
    echo [!] Gap loi khi khoi dong.
    pause
)
