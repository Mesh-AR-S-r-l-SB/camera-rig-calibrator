"""Main window: switches between the rig page and the calibration pages."""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from ..extrinsics_session import ExtrinsicsSession
from ..i18n import tr
from ..session import CalibrationSession
from ..storage.rig import RigStore
from . import theme
from .about import show_about
from .calib_page import CalibrationPage
from .extrinsics_page import ExtrinsicsPage
from .rig_page import RigPage

TITLE = "Intrinsics Calibrator - Mesh AR"


class MainWindow(QtWidgets.QMainWindow):
    """Holds the pages and the status bar."""

    language_requested = QtCore.Signal(str)

    def __init__(self, store: RigStore, session: CalibrationSession,
                 extrinsics: ExtrinsicsSession):
        super().__init__()
        self.setWindowTitle(TITLE)
        self.rig_page = RigPage(store)
        self.rig_page.calibrate_requested.connect(self._open_camera)
        self.rig_page.about_requested.connect(self.about)
        self.rig_page.language_requested.connect(self.language_requested)
        self.calib_page = CalibrationPage(session)
        self.calib_page.left.connect(self._show_rig)
        self.calib_page.message.connect(self.statusBar().showMessage)
        self.extrinsics_page = ExtrinsicsPage(extrinsics)
        self.rig_page.extrinsics_requested.connect(self._open_extrinsics)
        self.extrinsics_page.left.connect(self._show_rig)
        self.extrinsics_page.message.connect(self.statusBar().showMessage)
        self.pages = QtWidgets.QStackedWidget()
        self.pages.addWidget(self.rig_page)
        self.pages.addWidget(self.calib_page)
        self.pages.addWidget(self.extrinsics_page)
        self.setCentralWidget(self.pages)
        self.statusBar().showMessage(tr("Ready"))
        logo = theme.company_logo(22)
        logo.setContentsMargins(0, 2, 8, 4)
        self.statusBar().addPermanentWidget(logo)
        self.resize(1250, 780)  # size after leaving full screen
        QtGui.QShortcut(QtGui.QKeySequence("F11"), self, self._toggle_fullscreen)
        self.rig_page.reload()

    def _toggle_fullscreen(self):
        self.setWindowState(self.windowState() ^ QtCore.Qt.WindowFullScreen)

    def about(self):
        """Shows the About window."""
        show_about(self)

    # ---------------------------------------------------------- Navigation
    def _open_camera(self, name: str):
        self.setWindowTitle(f"{name} - {TITLE}")
        self.pages.setCurrentWidget(self.calib_page)
        self.calib_page.open(name)

    def _open_extrinsics(self):
        self.setWindowTitle(f"{tr('Extrinsics')} - {TITLE}")
        self.pages.setCurrentWidget(self.extrinsics_page)
        self.extrinsics_page.open()

    def _show_rig(self, camera: str | None = None):
        self.setWindowTitle(TITLE)
        self.statusBar().showMessage(tr("Ready"))
        self.rig_page.reload(select=camera)
        self.pages.setCurrentWidget(self.rig_page)

    def closeEvent(self, event):
        # only the page in use can refuse: the other has nothing to lose
        if not (self.calib_page.shutdown() and self.extrinsics_page.shutdown()):
            event.ignore()
            return
        super().closeEvent(event)
