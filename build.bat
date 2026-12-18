@echo off
cd /d "%~dp0"
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --onefile --noconsole --name AIProfile --add-data "ui;ui" app.py
echo.
echo Ready: dist\AIProfile.exe
pause
