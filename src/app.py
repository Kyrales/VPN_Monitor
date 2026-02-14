from __future__ import annotations

import sys
from pathlib import Path
import ctypes

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow


def main() -> None:
    # Fix for Windows Taskbar Icon not showing correctly
    # Set AppUserModelID to decouple from python/terminal grouping
    myappid = 'mycompany.vpnmonitor.app.1.0'
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    except Exception:
        pass

    app = QApplication(sys.argv)
    
    # Logic for determining the Base Directory
    # If Frozen (PyInstaller): sys.executable is the exe path.
    # The user wants config/logs relative to the exe.
    if getattr(sys, 'frozen', False):
        base_dir = Path(sys.executable).parent
    else:
        # Dev mode: src/app.py -> src/ -> project_root/
        base_dir = Path(__file__).resolve().parent.parent

    # Internal assets (icons) logic
    # In frozen mode, assets are in sys._MEIPASS
    # In dev mode, they are in base_dir / src / ui / img
    # We will pass a helper or just let MainWindow handle it if we adjust its logic.
    # Actually, let's keep it simple: We pass base_dir to MainWindow. 
    # MainWindow currently expects `base_dir` to be the project root in dev mode.
    # In frozen mode, `base_dir` is the folder with the exe.
    # BUT, the icons are NOT in `exe_folder/src/ui/img` if we bundle them.
    # They are in `sys._MEIPASS/ui/img` (assuming we add-data "src/ui/img;ui/img").
    # So we need to handle this distinction.
    
    # Let's verify if we need to pass a separate `assets_dir`.
    # Current MainWindow uses `self.base_dir / "src" / "ui" / "img"`.
    # We should probably pass an `assets_dir` explicitly or patch MainWindow.
    
    if getattr(sys, 'frozen', False):
        # Bundled assets location
        assets_dir = Path(sys._MEIPASS) / "ui" / "img"
    else:
        assets_dir = base_dir / "src" / "ui" / "img"

    # Set Window Icon for the App
    ico_name = "not_start.ico"
    ico_path = assets_dir / ico_name
    
    if ico_path.exists():
        app.setWindowIcon(QIcon(str(ico_path)))
        
    # We need to update MainWindow signature to accept assets_dir, 
    # OR we can just monkey-patch or modify MainWindow to be smarter.
    # Let's modify MainWindow to accept optional `assets_dir` or deduce it.
    # For now, let's just pass base_dir as before, but MainWindow needs to know about _MEIPASS if frozen.
    
    window = MainWindow(base_dir, assets_dir)
    window.resize(1200, 800)
    window.show()
    app.aboutToQuit.connect(window._stop_monitoring)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
