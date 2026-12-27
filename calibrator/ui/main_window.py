"""Main window: switches between the rig page and the calibration pages."""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from . import theme
from ..extrinsics_session import ExtrinsicsSession
from ..i18n import tr
from ..intrinsics_session import IntrinsicsSession
from ..storage.rig import RigStore
from .about import show_about
from .intrinsics_page import IntrinsicsPage
from .extrinsics_page import ExtrinsicsPage
from .rig_page import RigPage

TITLE = "Camera Rig Calibrator - Mesh AR"


class MainWindow(QtWidgets.QMainWindow):
    """Holds the pages and the status bar."""

    language_requested = QtCore.Signal(str)

    def __init__(self, store: RigStore, session: IntrinsicsSession,
                 extrinsics: ExtrinsicsSession):
        super().__init__()
        self.setWindowTitle(TITLE)
        self.rig_page = RigPage(store)
        self.rig_page.intrinsics_requested.connect(self._open_camera)
        self.rig_page.about_requested.connect(self.about)
        self.rig_page.language_requested.connect(self.language_requested)
        self.intrinsics_page = IntrinsicsPage(session)
        self.intrinsics_page.left.connect(self._show_rig)
        self.intrinsics_page.message.connect(self.statusBar().showMessage)
        self.extrinsics_page = ExtrinsicsPage(extrinsics)
        self.rig_page.extrinsics_requested.connect(self._open_extrinsics)
        self.extrinsics_page.left.connect(self._show_rig)
        self.extrinsics_page.message.connect(self.statusBar().showMessage)
        self.pages = QtWidgets.QStackedWidget()
        self.pages.addWidget(self.rig_page)
        self.pages.addWidget(self.intrinsics_page)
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
        self.pages.setCurrentWidget(self.intrinsics_page)
        self.intrinsics_page.open(name)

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
        if not (self.intrinsics_page.shutdown() and self.extrinsics_page.shutdown()):
            event.ignore()
            return
        super().closeEvent(event)
