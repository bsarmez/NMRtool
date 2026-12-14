import os
import sys

os.environ["QT_API"] = "pyqt6"

from PyQt6.QtWidgets import QApplication, QMessageBox
from database import NMRDatabase
from main_window import NMRApp


def main():
    app = QApplication(sys.argv)
    try:
        db = NMRDatabase()
    except FileNotFoundError as e:
        QMessageBox.critical(
            None,
            "Database Missing",
            f"{e}\n\nPlease ensure 'nmr_impurities.sqlite' is inside the 'data/' folder.",
        )
        sys.exit(1)

    window = NMRApp(db)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()