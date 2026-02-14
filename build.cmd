@echo off
echo Installing PyInstaller...
pip install pyinstaller

echo Building VPNMonitor...
pyinstaller --clean ^
            --noconsole ^
            --onefile ^
            --name "VPNMonitor" ^
            --icon "src/ui/img/not_start.ico" ^
            --add-data "src/ui/img;ui/img" ^
            src/app.py

echo.
echo Cleaning up build artifacts...
if exist build rmdir /s /q build
if exist VPNMonitor.spec del /q VPNMonitor.spec

echo Build complete! The executable is in the "dist" folder.
pause
