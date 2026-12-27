"""About window and licence texts."""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from ..i18n import tr
from ..resources import APP_NAME, ORG_LEGAL, ORG_SITE, license_files, resource_path
from . import theme


class LicensesDialog(QtWidgets.QDialog):
    """Licence files on the left, the selected one on the right."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Licences"))
        self.resize(1000, 640)
        self.files = license_files()
        self.list = QtWidgets.QListWidget()
        self.list.addItems([p.name for p in self.files])
        self.list.setFixedWidth(260)
        self.text = QtWidgets.QTextBrowser()
        self.text.setOpenExternalLinks(True)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.list)
        row.addWidget(self.text, 1)
        column = QtWidgets.QVBoxLayout(self)
        column.addLayout(row, 1)
        column.addWidget(buttons)
        self.list.currentRowChanged.connect(self._show)
        self.list.setCurrentRow(0)

    def _show(self, row: int):
        path = self.files[row]
        content = path.read_text(encoding="utf-8", errors="replace")
        if path.suffix == ".md":
            self.text.setFont(self.font())
            self.text.setMarkdown(content)
        else:  # licence texts are shown exactly as written
            self.text.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont))
            self.text.setPlainText(content)


def show_about(parent: QtWidgets.QWidget):
    """Centred column: the app on top, the company behind it below."""
    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle(tr("About"))
    column = QtWidgets.QVBoxLayout(dialog)
    column.setContentsMargins(40, 28, 40, 20)
    column.setSpacing(0)
    column.setSizeConstraint(QtWidgets.QLayout.SetFixedSize)

    def add(widget, space: int = 0):
        column.addSpacing(space)
        column.addWidget(widget, 0, QtCore.Qt.AlignHCenter)

    def label(text: str, style: str = "") -> QtWidgets.QLabel:
        widget = QtWidgets.QLabel(text)
        widget.setAlignment(QtCore.Qt.AlignCenter)
        widget.setStyleSheet(style)
        return widget

    icon = QtWidgets.QLabel()
    ratio = parent.devicePixelRatioF()
    pixmap = QtGui.QPixmap(resource_path("logo.png")).scaled(
        round(88 * ratio), round(88 * ratio),
        QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
    pixmap.setDevicePixelRatio(ratio)
    icon.setPixmap(pixmap)
    add(icon)
    add(label(APP_NAME, "font-size:20px;font-weight:bold;"), 8)

    line = QtWidgets.QFrame()
    line.setFixedSize(260, 1)
    line.setStyleSheet("background:palette(button);")
    add(line, 20)

    small = "font-size:11px;color:palette(mid);"
    add(label(tr("Developed by"), small), 18)
    add(theme.company_logo(resource_path("mesh-ar.svg"), 36), 8)
    add(label("Via Nino Dall'Oro 6, 26900 Lodi (LO)<br>"
              f"{tr('VAT no.')} 14970200961", small), 12)
    link = label(f'<a href="{ORG_SITE}">mesh-ar.dev</a>')
    link.setOpenExternalLinks(True)
    add(link, 10)
    add(label(f"© 2026 {ORG_LEGAL}", small), 18)
    add(label(tr("Released under the Apache 2.0 licence"), small), 4)
    add(label(tr("Uses Qt and PySide6, OpenCV and FFmpeg"), small), 4)

    buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok)
    buttons.setCenterButtons(True)
    buttons.accepted.connect(dialog.accept)
    licenses = buttons.addButton(tr("Licences"), QtWidgets.QDialogButtonBox.ActionRole)
    licenses.clicked.connect(lambda: LicensesDialog(dialog).exec())
    column.addSpacing(16)
    column.addWidget(buttons)
    dialog.exec()
