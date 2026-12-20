@echo off
rem Builds dist\PocketMicReceiver\PocketMicReceiver.exe: a PyInstaller one-folder app without a
rem console window. Copy the whole dist\PocketMicReceiver folder wherever you like.
setlocal
cd /d "%~dp0"

python tools\make_icon.py "%~dp0build\PocketMic.ico" || goto :failed

python -m PyInstaller --noconfirm --clean --onedir --windowed ^
    --name PocketMicReceiver ^
    --icon "%~dp0build\PocketMic.ico" ^
    --collect-binaries pywebrtc_audio ^
    --exclude-module PySide6.QtQml ^
    --exclude-module PySide6.QtQuick ^
    --exclude-module PySide6.QtNetwork ^
    --exclude-module PySide6.QtSql ^
    --exclude-module PySide6.QtPdf ^
    --exclude-module PySide6.QtOpenGL ^
    --exclude-module PySide6.QtOpenGLWidgets ^
    --exclude-module PySide6.QtDBus ^
    --exclude-module PySide6.QtPrintSupport ^
    --exclude-module PySide6.QtTest ^
    --exclude-module PySide6.QtXml ^
    --exclude-module tkinter ^
    --exclude-module matplotlib ^
    --distpath "%~dp0dist" ^
    --workpath "%~dp0build\pyinstaller" ^
    --specpath "%~dp0build" ^
    "%~dp0PocketMic.pyw" || goto :failed

echo.
echo Built %~dp0dist\PocketMicReceiver\PocketMicReceiver.exe
exit /b 0

:failed
echo.
echo Build FAILED.
exit /b 1
