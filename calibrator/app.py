"""The application: what lives as long as the program, and the interface language."""
from __future__ import annotations

import sys

from PySide6 import QtCore, QtWidgets

from . import i18n
from .extrinsics_session import ExtrinsicsSession
from .i18n import tr
from .intrinsics_session import IntrinsicsSession
from .resources import APP_NAME, ORG_NAME, app_icon
from .storage.rig import RigStore
from .storage.settings import Settings
from .ui import theme
from .ui.main_window import MainWindow


class Application(QtWidgets.QApplication):
    """Reads the user's files and shows the main window."""

    def __init__(self):
        if sys.platform == "win32":  # correct icon in the taskbar
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "MeshAR.IntrinsicsCalibrator")
        super().__init__(sys.argv)
        theme.apply(self)
        self.setApplicationName(APP_NAME)
        self.setOrganizationName(ORG_NAME)
        self.setWindowIcon(app_icon())
        self.store = RigStore()
        self.settings = Settings.load()
        self.translator: QtCore.QTranslator | None = None
        self._use_language(self.settings.language)
        self.window = self._new_window()
        self.window.showMaximized()

    def change_language(self, code: str):
        """Saves the choice and rebuilds the window; only reachable from the rig page."""
        if code == i18n.language():
            return
        error = None
        try:
            self.settings.update(language=code)
        except OSError as exc:
            error = exc
        self._use_language(code)
        old, self.window = self.window, self._new_window()
        self.window.restoreGeometry(old.saveGeometry())
        self.window.show()
        if error:
            self.window.statusBar().showMessage(
                tr("Settings not saved: {error}").format(error=error))
        old.close()
        old.deleteLater()

    def _new_window(self) -> MainWindow:
        window = MainWindow(self.store, IntrinsicsSession(self.store, self.settings),
                            ExtrinsicsSession(self.store, self.settings))
        window.language_requested.connect(self.change_language)
        return window

    def _use_language(self, code: str):
        """Sets the language of the app and of Qt's own buttons (Yes, No, Cancel)."""
        i18n.set_language(code)
        if self.translator:
            self.removeTranslator(self.translator)
        self.translator = QtCore.QTranslator(self)
        folder = QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.TranslationsPath)
        if self.translator.load(f"qtbase_{i18n.language()}", folder):
            self.installTranslator(self.translator)
