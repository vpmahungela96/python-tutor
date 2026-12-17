"""Python Tutor: start the app with  python main.py"""

import sys

from PySide6.QtWidgets import QApplication

from app.main_window import APP_NAME, MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")   # draws a matching light or dark look (see app/theme.py)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
