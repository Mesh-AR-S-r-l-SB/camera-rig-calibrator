"""Creation and start of the application."""
from __future__ import annotations

import sys

from PySide6 import QtWidgets

from .resources import APP_NAME, ORG_NAME, app_icon
from .ui import theme
from .ui.language import preferred_language, use_language
from .ui.main_window import MainWindow


def create_app() -> QtWidgets.QApplication:
    """The application with its main window, ready to run."""
    if sys.platform == "win32":  # correct icon in the taskbar
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MeshAR.IntrinsicsCalibrator")
    app = QtWidgets.QApplication(sys.argv)
    theme.apply(app)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setWindowIcon(app_icon())
    use_language(app, preferred_language())
    app.window = MainWindow()
    app.window.showMaximized()
    return app


def main():
    """Entry point: runs the application until its window is closed."""
    sys.exit(create_app().exec())
