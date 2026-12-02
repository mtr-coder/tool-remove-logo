@echo off
setlocal
cd /d "%~dp0"
title Dong goi Video Logo Remover thanh EXE

echo ======================================================
echo    DONG GOI VIDEO LOGO REMOVER THANH FILE CHAY (.EXE)
echo ======================================================
echo.

REM 1. Kiem tra moi truong ao
if exist "venv\Scripts\activate.bat" (
    venv\Scripts\python.exe --version >nul 2>&1
    if errorlevel 1 (
        echo [LOI] Moi truong ao venv bi loi duong dan Python! Hay chay run.bat de tu dong sua lai.
        pause
        exit /b 1
    )
    call "venv\Scripts\activate.bat"
) else (
    where python >nul 2>&1
    if %ERRORLEVEL% NEQ 0 (
        echo [LOI] Khong tim thay Python! Hay chay run.bat truoc de tao moi truong.
        pause
        exit /b 1
    )
)

REM 2. Cai dat PyInstaller
echo [1/3] Kiem tra cong cu dong goi PyInstaller...
pip show pyinstaller >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo Dang cai dat pyinstaller...
    pip install pyinstaller
    if %ERRORLEVEL% NEQ 0 (
        echo [LOI] Khong the cai dat pyinstaller!
        pause
        exit /b 1
    )
)

REM 3. Chay PyInstaller dong goi
echo [2/3] Dang tien hanh build ung dung exe...
pyinstaller --noconfirm --onedir --windowed ^
    --name "mtr-remove-logo-video" ^
    --hidden-import "PySide6.QtCore" ^
    --hidden-import "PySide6.QtGui" ^
    --hidden-import "PySide6.QtWidgets" ^
    --hidden-import "cv2" ^
    --hidden-import "numpy" ^
    main.py

if %ERRORLEVEL% NEQ 0 (
    echo [LOI] Qua trinh dong goi that bai!
    pause
    exit /b 1
)

REM 4. Tao thu muc ffmpeg trong thu muc dist
if not exist "dist\mtr-remove-logo-video\ffmpeg" (
    mkdir "dist\mtr-remove-logo-video\ffmpeg"
)

REM Neu o thu muc goc da co ffmpeg thi copy sang
if exist "ffmpeg\ffmpeg.exe" (
    echo Dang sao chep ffmpeg tu thu muc goc vao ban dong goi...
    copy /y "ffmpeg\ffmpeg.exe" "dist\mtr-remove-logo-video\ffmpeg\" >nul
    copy /y "ffmpeg\ffprobe.exe" "dist\mtr-remove-logo-video\ffmpeg\" >nul
)

echo.
echo ======================================================
echo [3/3] DONG GOI THANH CONG!
echo ======================================================
echo Thu muc ung dung: dist\mtr-remove-logo-video\
echo File chay: dist\mtr-remove-logo-video\mtr-remove-logo-video.exe
echo.
echo HUONG DAN THEM FFMPEG DE CHAY DOC LAP:
echo 1. Tai ffmpeg essentials tu https://ffmpeg.org/download.html
echo 2. Sao chep 2 file:
echo    - ffmpeg.exe
echo    - ffprobe.exe
echo    vao thu muc: dist\mtr-remove-logo-video\ffmpeg\
echo 3. Gio ban co the copy toan bo thu muc 'dist\mtr-remove-logo-video' mang sang may khac chay truc tiep!
echo ======================================================
echo.
pause
