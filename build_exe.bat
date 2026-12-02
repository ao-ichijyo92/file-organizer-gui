@echo off
rem ASCII only on purpose (avoids code page problems in cmd).
cd /d "%~dp0"
echo === Installing PyInstaller ===
python -m pip install pyinstaller || goto :error
echo === Building exe ===
python -m PyInstaller --noconfirm --clean --onefile --noconsole --name FileOrganizer app_gui.py || goto :error
python -c "import os; os.replace('dist/FileOrganizer.exe', 'dist/file-organizer.exe')" || goto :error
echo Done: see the dist folder.
pause
exit /b 0
:error
echo Build failed. Please check the messages above.
pause
exit /b 1
