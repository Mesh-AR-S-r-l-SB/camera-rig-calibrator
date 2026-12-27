"""Start page: the cameras that make up the rig."""
from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtWidgets

from .. import i18n
from ..i18n import tr
from ..models import Language
from ..storage.rig import Camera, RigStore
from . import theme
from .rig_view import RigView


def _resolution_spins(width: int, height: int):
    """The two resolution fields (0 = auto) and the widget placing them side by side."""
    w = QtWidgets.QSpinBox(maximum=7680, specialValueText="auto", value=width)
    h = QtWidgets.QSpinBox(maximum=4320, specialValueText="auto", value=height)
    row = QtWidgets.QWidget()
    layout = QtWidgets.QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(w, 1)
    layout.addWidget(QtWidgets.QLabel("×"))
    layout.addWidget(h, 1)
    return w, h, row


def _soft_highlight(palette) -> str:
    """Soft selection colour: a quarter of the highlight over the background.

    Opaque, so that whatever the style draws under the cell does not show through.
    """
    base, accent = palette.base().color(), palette.highlight().color()
    channels = zip(base.getRgb()[:3], accent.getRgb()[:3])
    return "#" + "".join(f"{round(b * 0.75 + a * 0.25):02x}" for b, a in channels)


class RowDelegate(QtWidgets.QStyledItemDelegate):
    """The table selects whole rows: no cell is highlighted on its own."""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.state &= ~(QtWidgets.QStyle.State_HasFocus | QtWidgets.QStyle.State_MouseOver)


class CameraDialog(QtWidgets.QDialog):
    """Data of a rig camera: name, source, resolution."""

    def __init__(self, parent, title: str, taken: set[str], name: str, source: str,
                 resolution: tuple[int, int]):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(360)
        self.taken = taken
        self.name = QtWidgets.QLineEdit(name)
        self.source = QtWidgets.QLineEdit(source)
        self.source.setToolTip(tr("Index (0, 1, ...) or RTSP/HTTP URL of the camera"))
        self.width_spin, self.height_spin, res = _resolution_spins(*resolution)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.ok = buttons.button(QtWidgets.QDialogButtonBox.Ok)
        self.error = QtWidgets.QLabel()
        form = QtWidgets.QFormLayout(self)
        form.addRow(tr("Name"), self.name)
        form.addRow(tr("Source"), self.source)
        form.addRow(tr("Resolution"), res)
        form.addRow(self.error)
        form.addRow(buttons)
        self.name.textChanged.connect(self._validate)
        self.source.textChanged.connect(self._validate)
        self._validate()

    def _validate(self):
        name = self.name.text().strip()
        duplicate = name in self.taken
        self.error.setText(tr("Name already used in the rig") if duplicate else "")
        self.ok.setEnabled(bool(name and self.source.text().strip()) and not duplicate)

    def values(self) -> tuple[str, str, tuple[int, int]]:
        """Name, source and resolution."""
        return (self.name.text().strip(), self.source.text().strip(),
                (self.width_spin.value(), self.height_spin.value()))


class RigPage(QtWidgets.QWidget):
    """List of the cameras, with the actions to manage them."""

    intrinsics_requested = QtCore.Signal(str)
    extrinsics_requested = QtCore.Signal()
    about_requested = QtCore.Signal()
    language_requested = QtCore.Signal(str)

    def __init__(self, store: RigStore):
        super().__init__()
        self.store = store

        title = QtWidgets.QLabel(tr("Cameras"))
        title.setStyleSheet("font-size:18px;font-weight:bold;")

        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr("Name"), tr("Source"), tr("Resolution"), tr("Status")])
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        # Draw the row as one piece, with no boxes around single cells
        self.table.setItemDelegate(RowDelegate(self.table))
        self.table.setShowGrid(False)
        self.table.setStyleSheet(
            "QTableView::item { border: none; padding: 0 8px; }"
            "QTableView::item:selected {"
            f" background: {_soft_highlight(self.palette())}; color: palette(text); }}")
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.cellDoubleClicked.connect(lambda *_: self._open())

        self.view = RigView()
        self.contents = QtWidgets.QStackedWidget()  # the list, or the rig in 3D
        self.contents.addWidget(self.table)
        self.contents.addWidget(self.view)
        self.hint = QtWidgets.QLabel()

        def button(text, slot):
            b = QtWidgets.QPushButton(text)
            b.clicked.connect(lambda _: slot())
            return b

        actions = QtWidgets.QHBoxLayout()
        actions.addWidget(button(tr("Add…"), self._add))
        self.edit_btn = button(tr("Edit…"), self._edit)
        self.remove_btn = button(tr("Remove"), self._remove)
        self.export_btn = button(tr("Export…"), self._export)
        self.export_btn.setToolTip(tr("Save a copy of the camera file"))
        self.view_btn = button("", self._toggle_view)
        self.calibrate_btn = button(tr("Calibrate"), self.extrinsics_requested.emit)
        self.calibrate_btn.setToolTip(
            tr("Extrinsic calibration: needs at least two cameras with valid intrinsics"))
        actions.addWidget(self.edit_btn)
        actions.addWidget(self.remove_btn)
        actions.addStretch(1)
        actions.addWidget(self.export_btn)
        actions.addWidget(self.view_btn)
        actions.addWidget(self.calibrate_btn)

        header = QtWidgets.QHBoxLayout()
        header.addWidget(title, 1)
        # Flat like "?": the current flag, with the other languages in a menu
        language = QtWidgets.QPushButton()
        language.setIcon(theme.flag(i18n.language()))
        language.setIconSize(theme.FLAG_SIZE)
        language.setFixedSize(40, 28)
        language.setFlat(True)
        language.setToolTip(tr("Language"))
        language.setAccessibleName(tr("Language"))
        language.setStyleSheet("QPushButton { padding: 0; }"
                               "QPushButton::menu-indicator { image: none; width: 0; }")
        menu = QtWidgets.QMenu(language)
        for code in Language:
            action = menu.addAction(theme.flag(code), code.label)
            action.triggered.connect(lambda _, c=code: self.language_requested.emit(c))
        language.setMenu(menu)
        header.addWidget(language)
        about = button("?", self.about_requested.emit)
        about.setStyleSheet("padding: 0;")
        about.setToolTip(tr("About…"))
        about.setFixedSize(40, 28)
        about.setFlat(True)
        header.addWidget(about)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(header)
        layout.addWidget(self.hint)
        layout.addWidget(self.contents, 1)
        layout.addLayout(actions)
        self._show_contents(self.table)

    # --------------------------------------------------------------- List
    def reload(self, select: str | None = None):
        select = select or self.selected()
        try:
            cameras = self.store.cameras
        except (OSError, ValueError) as exc:
            cameras = {}
            self._warn(tr("Cannot read the camera file"), exc)
        self.table.setRowCount(0)
        for row, (name, camera) in enumerate(cameras.items()):
            width, height = camera.resolution
            cells = [name, camera.source,
                     f"{width}×{height}" if width and height else "auto", camera.status]
            self.table.insertRow(row)
            for column, text in enumerate(cells):
                self.table.setItem(row, column, QtWidgets.QTableWidgetItem(text))
            self.table.item(row, 3).setToolTip(camera.status_detail)
            if name == select:
                self.table.selectRow(row)
        self.calibrate_btn.setEnabled(
            sum(camera.has_valid_intrinsics for camera in cameras.values()) >= 2)
        self.view.show_cameras(cameras)
        self.view_btn.setEnabled(bool(self.view.cameras))
        self.view_btn.setToolTip("" if self.view.cameras else
                                 tr("No camera has a pose yet: calibrate the rig first"))
        if not self.view.cameras:
            self._show_contents(self.table)
        else:
            self._update_buttons()

    def _toggle_view(self):
        self._show_contents(self.view if self.contents.currentWidget() is self.table
                            else self.table)

    def _show_contents(self, widget: QtWidgets.QWidget):
        """Shows the list or the 3D view, with the texts and buttons that go with it."""
        self.contents.setCurrentWidget(widget)
        listed = widget is self.table
        self.view_btn.setText(tr("3D view") if listed else tr("Camera list"))
        self.hint.setText(tr("Double-click a camera to calibrate its intrinsics") if listed
                          else tr("Drag to rotate, wheel to zoom, double-click to reset the view"))
        self._update_buttons()

    def selected(self) -> str | None:
        rows = self.table.selectionModel().selectedRows()
        return self.table.item(rows[0].row(), 0).text() if rows else None

    def _update_buttons(self):
        # in the 3D view the selected row is not in sight
        listed = self.contents.currentWidget() is self.table
        for b in (self.edit_btn, self.remove_btn):
            b.setEnabled(listed and self.selected() is not None)
        self.export_btn.setEnabled(self.table.rowCount() > 0)

    # ------------------------------------------------------------ Actions
    def _warn(self, title: str, exc: Exception):
        QtWidgets.QMessageBox.warning(self, title, str(exc))

    def _ask(self, title: str, name: str = "", source: str = "0",
             resolution: tuple[int, int] = (1280, 720)):
        """Opens the dialog; returns (name, source, resolution), or None if cancelled."""
        taken = {self.table.item(row, 0).text() for row in range(self.table.rowCount())}
        dialog = CameraDialog(self, title, taken - {name}, name, source, resolution)
        return dialog.values() if dialog.exec() == QtWidgets.QDialog.Accepted else None

    def _add(self):
        values = self._ask(tr("Add camera"))
        if values:
            name, source, resolution = values
            self._write(name, Camera().with_setup(source, resolution))

    def _edit(self):
        old = self.selected()
        if old is None:
            return
        camera = self.store.cameras[old]
        values = self._ask(tr("Edit camera"), old, camera.source, camera.resolution)
        if values:
            name, source, resolution = values
            self._write(name, camera.with_setup(source, resolution), old)

    def _write(self, name: str, camera: Camera, old: str | None = None):
        try:
            self.store.put(name, camera, old)
        except (OSError, ValueError) as exc:
            self._warn(tr("Save failed"), exc)
        self.reload(select=name)

    def _remove(self):
        name = self.selected()
        if name is None or QtWidgets.QMessageBox.question(
                self, tr("Remove camera"),
                tr("Remove “{name}” from the rig, including its calibration?").format(name=name)
        ) != QtWidgets.QMessageBox.Yes:
            return
        try:
            self.store.remove(name)
        except (OSError, ValueError) as exc:
            self._warn(tr("Removal failed"), exc)
        self.reload()

    def _open(self):
        name = self.selected()
        if name is not None:
            self.intrinsics_requested.emit(name)

    def _export(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, tr("Export cameras"), "cameras.yaml", "YAML (*.yaml *.yml)")
        if not path:
            return
        try:
            self.store.export(Path(path))
        except (OSError, ValueError) as exc:
            self._warn(tr("Export failed"), exc)
