"""Main window: switches between the rig page and the calibration page."""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from .. import i18n
from ..i18n import tr
from ..resources import app_icon, resource_path
from ..storage.rig import Camera, RigStore
from ..storage.settings import Settings
from . import theme
from .about import show_about
from .calib_page import CalibrationPage
from .language import use_language
from .rig_page import RigPage

TITLE = "Intrinsics Calibrator - Mesh AR"


class MainWindow(QtWidgets.QMainWindow):
    """Holds the two pages, the status bar and the language choice."""

    def __init__(self, store: RigStore, settings: Settings):
        super().__init__()
        self.store = store
        self.settings = settings
        self.setWindowTitle(TITLE)
        self.setWindowIcon(app_icon())
        self.rig_page = RigPage(store)
        self.rig_page.calibrate_requested.connect(self._open_camera)
        self.rig_page.about_requested.connect(self.about)
        self.rig_page.language_requested.connect(self.change_language)
        self.calib_page = CalibrationPage(store, settings)
        self.calib_page.left.connect(self._show_rig)
        self.calib_page.message.connect(self.statusBar().showMessage)
        self.pages = QtWidgets.QStackedWidget()
        self.pages.addWidget(self.rig_page)
        self.pages.addWidget(self.calib_page)
        self.setCentralWidget(self.pages)
        self.statusBar().showMessage(tr("Ready"))
        logo = theme.company_logo(resource_path("mesh-ar.svg"), 22)
        logo.setContentsMargins(0, 2, 8, 4)
        self.statusBar().addPermanentWidget(logo)
        self.resize(1250, 780)  # size after leaving full screen
        QtGui.QShortcut(QtGui.QKeySequence("F11"), self, self._toggle_fullscreen)
        self.rig_page.reload()

    def change_language(self, code: str):
        """Saves the choice and rebuilds the window; only reachable from the rig page."""
        if code == i18n.language():
            return
        try:
            self.settings.update(language=code)
        except OSError as exc:
            self.statusBar().showMessage(tr("Settings not saved: {error}").format(error=exc))
        app = QtWidgets.QApplication.instance()
        use_language(app, code)
        window = MainWindow(self.store, self.settings)
        window.restoreGeometry(self.saveGeometry())
        window.show()
        app.window = window  # keeps it alive
        self.close()
        self.deleteLater()

    def _toggle_fullscreen(self):
        self.setWindowState(self.windowState() ^ QtCore.Qt.WindowFullScreen)

    def about(self):
        show_about(self)

    # ---------------------------------------------------------- Navigation
    def _open_camera(self, name: str, camera: Camera):
        self.setWindowTitle(f"{name} - {TITLE}")
        self.pages.setCurrentWidget(self.calib_page)
        self.calib_page.open(name, camera)

    def _show_rig(self, camera: str):
        self.setWindowTitle(TITLE)
        self.statusBar().showMessage(tr("Ready"))
        self.rig_page.reload(select=camera)
        self.pages.setCurrentWidget(self.rig_page)

    def closeEvent(self, event):
        if not self.calib_page.shutdown():
            event.ignore()
            return
        super().closeEvent(event)
