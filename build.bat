@echo off
cd /d "%~dp0"
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --onefile --noconsole --name AIProfile --icon ui\icon.ico --add-data "ui;ui" --add-data "webchat_sites.json;." app.py
copy /y webchat_sites.json dist\ >nul
echo.
echo Ready: dist\AIProfile.exe (webchat_sites.json next to it can be edited)
pause
