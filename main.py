import sys
import os
import ctypes

# Qt6 automatically handles Per-Monitor v2 DPI Awareness on Windows


from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from app.ui.main_window import MainWindow
from app.utils.logger import logger


def main():
    logger.info("Starting PDF Article Clipper Application...")

    # Configure High DPI scaling policy in Qt6
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("PDF Article Clipper")
    app.setOrganizationName("Antigravity")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
