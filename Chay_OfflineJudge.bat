@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist "%LOCALAPPDATA%\Python\bin\python.exe" (
    set "PATH=%LOCALAPPDATA%\Python\bin;%PATH%"
)

echo Dang khoi dong OfflineJudge Server tai http://127.0.0.1:8000 ...
echo Nhan Ctrl+C de dung server.
echo.

start /b cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8000"
python -m judge serve --host 127.0.0.1 --port 8000

echo.
pause
