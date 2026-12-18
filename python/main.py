import os
import sys

# Force Matplotlib/Qt bindings to use PyQt6 before importing Qt/GUI modules
os.environ["QT_API"] = "pyqt6"

from PyQt6.QtWidgets import QApplication, QMessageBox
from database import NMRDatabase
from main_window import NMRApp
from theme import ThemeManager, apply_windows_titlebar_theme, set_theme_manager


def main() -> None:
    """Bootstrap the PyQt6 application, apply the active theme, and launch NMRApp."""
    app = QApplication(sys.argv)
    # Fusion ensures consistent QSS styling across Windows, macOS, and Linux widgets
    app.setStyle("Fusion")

    # Resolve and apply the persisted or OS-preferred theme before any window or
    # dialog (including startup error boxes) is created or displayed
    theme_manager = ThemeManager()
    set_theme_manager(theme_manager)
    theme_manager.apply(persist=False)

    try:
        db = NMRDatabase()
    except FileNotFoundError as e:
        QMessageBox.critical(
            None,
            "Database Missing",
            f"{e}\n\nPlease ensure 'nmr_impurities.sqlite' is inside the 'data/' folder.",
        )
        sys.exit(1)

    window = NMRApp(db, theme_manager=theme_manager)
    window.show()
    # Sync the native Windows 10/11 titlebar after the HWND is created
    apply_windows_titlebar_theme(window, theme_manager.is_dark)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()