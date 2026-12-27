"""Target and calibration options, remembered between runs."""
from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from ..i18n import tr
from ..storage import settings
from ..vision import calibration
from ..vision.board import ARUCO_DICTS, PATTERNS, Board, board_svg


class SetupPanel(QtWidgets.QWidget):
    """Target description and calibration options."""

    changed = QtCore.Signal(str)  # key of the modified setting
    message = QtCore.Signal(str)  # for the status bar

    def __init__(self):
        super().__init__()
        self.settings_path = settings.default_path()
        self._build_ui()
        self._load_settings()
        self._connect_settings()

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Target
        tgt = QtWidgets.QGroupBox(tr("Target"))
        f = QtWidgets.QFormLayout(tgt)
        self.pattern = QtWidgets.QComboBox()
        for key, label in PATTERNS.items():
            self.pattern.addItem(tr(label), key)
        self.pattern.currentIndexChanged.connect(self._pattern_changed)
        self.cols = QtWidgets.QSpinBox(minimum=3, maximum=60, value=9)
        self.rows = QtWidgets.QSpinBox(minimum=3, maximum=60, value=6)
        self.square = QtWidgets.QDoubleSpinBox(decimals=2, minimum=0.1, maximum=2000,
                                               value=19.0, suffix=" mm")
        self.marker = QtWidgets.QDoubleSpinBox(decimals=2, minimum=0.1, maximum=2000,
                                               value=14.0, suffix=" mm")
        self.dict_combo = QtWidgets.QComboBox()
        self.dict_combo.addItems(ARUCO_DICTS)
        self.dict_combo.setCurrentText("DICT_5X5_250")
        gen = QtWidgets.QPushButton("SVG…")
        gen.setToolTip(tr("Generate a printable target (SVG)"))
        gen.clicked.connect(self._export_board)
        kind = QtWidgets.QHBoxLayout()
        kind.addWidget(self.pattern, 1)
        kind.addWidget(gen)
        grid = QtWidgets.QHBoxLayout()
        grid.addWidget(self.cols, 1)
        grid.addWidget(QtWidgets.QLabel("×"))
        grid.addWidget(self.rows, 1)
        sizes = QtWidgets.QHBoxLayout()
        sizes.addWidget(self.square, 1)
        sizes.addWidget(self.marker, 1)
        self.grid_label = QtWidgets.QLabel()
        self.size_label = QtWidgets.QLabel()
        self.dict_row = (QtWidgets.QLabel(tr("Dictionary")), self.dict_combo)
        f.addRow(tr("Type"), kind)
        f.addRow(self.grid_label, grid)
        f.addRow(self.size_label, sizes)
        f.addRow(*self.dict_row)
        layout.addWidget(tgt)
        self._pattern_changed()

        # Options
        opt = QtWidgets.QGroupBox(tr("Calibration"))
        f = QtWidgets.QFormLayout(opt)
        self.model = QtWidgets.QComboBox()
        for key, label in calibration.MODELS.items():
            self.model.addItem(tr(label), key)
        self.model.setCurrentIndex(self.model.findData("rational_polynomial"))
        self.accept_all = QtWidgets.QCheckBox(tr("Accept every view (no diversity filter)"))
        self.reject = QtWidgets.QCheckBox(tr("Automatically reject outlier views"))
        self.reject.setChecked(True)
        self.speed = QtWidgets.QDoubleSpinBox(decimals=1, minimum=0, maximum=100,
                                              value=4.0, suffix=" px")
        self.speed.setToolTip(
            tr("Maximum target movement between two frames (0 = off). Avoids blurred samples."))
        f.addRow(tr("Model"), self.model)
        advanced = QtWidgets.QWidget(visible=False)
        adv = QtWidgets.QFormLayout(advanced)
        adv.setContentsMargins(0, 0, 0, 0)
        adv.addRow(tr("Max movement"), self.speed)
        adv.addRow(self.accept_all)
        adv.addRow(self.reject)
        toggle = QtWidgets.QToolButton(text=tr("Advanced"), checkable=True, autoRaise=True)
        toggle.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        toggle.setArrowType(QtCore.Qt.RightArrow)
        toggle.toggled.connect(advanced.setVisible)
        toggle.toggled.connect(lambda on: toggle.setArrowType(
            QtCore.Qt.DownArrow if on else QtCore.Qt.RightArrow))
        f.addRow(toggle)
        f.addRow(advanced)
        layout.addWidget(opt)

    def _pattern_changed(self):
        pattern = self.pattern.currentData()
        names = {"charuco": tr("Squares"), "chessboard": tr("Inner corners")}
        self.grid_label.setText(names.get(pattern, tr("Circles")))
        self.cols.setToolTip(tr("Horizontal (columns)"))
        self.rows.setToolTip(tr("Vertical (rows)"))
        charuco = pattern == "charuco"
        self.size_label.setText(tr("Side / marker") if charuco else tr("Side / spacing"))
        self.square.setToolTip(tr("Square side") if charuco else tr("Side / spacing"))
        self.marker.setToolTip(tr("Marker side"))
        for w in (self.marker, *self.dict_row):
            w.setVisible(charuco)
        if charuco and self.cols.value() == 9 and self.rows.value() == 6:
            self.cols.setValue(7)
            self.rows.setValue(5)

    # ----------------------------------------------------------- Settings
    def _setting_widgets(self) -> dict:
        # Order matters: the target type must be set before its sizes.
        return {"pattern": self.pattern, "cols": self.cols, "rows": self.rows,
                "square_mm": self.square, "marker_mm": self.marker,
                "dictionary": self.dict_combo, "model": self.model,
                "max_speed_px": self.speed, "accept_all": self.accept_all,
                "reject_outliers": self.reject}

    def _load_settings(self):
        stored = settings.load(self.settings_path)
        for key, widget in self._setting_widgets().items():
            if key not in stored:
                continue
            value = stored[key]
            try:
                if isinstance(widget, QtWidgets.QComboBox):
                    index = (widget.findData(value) if widget.itemData(0) is not None
                             else widget.findText(str(value)))
                    if index >= 0:
                        widget.setCurrentIndex(index)
                elif isinstance(widget, QtWidgets.QCheckBox):
                    widget.setChecked(bool(value))
                else:
                    widget.setValue(type(widget.value())(value))
            except (TypeError, ValueError):
                pass  # invalid value: keep the default

    def _connect_settings(self):
        for key, widget in self._setting_widgets().items():
            if isinstance(widget, QtWidgets.QComboBox):
                signal = widget.currentIndexChanged
            elif isinstance(widget, QtWidgets.QCheckBox):
                signal = widget.toggled
            else:
                widget.setKeyboardTracking(False)  # not on every typed digit
                signal = widget.valueChanged
            signal.connect(lambda *_, k=key: self._setting_changed(k))

    def _setting_changed(self, key: str):
        values = {}
        for name, widget in self._setting_widgets().items():
            if isinstance(widget, QtWidgets.QComboBox):
                data = widget.currentData()
                values[name] = widget.currentText() if data is None else data
            elif isinstance(widget, QtWidgets.QCheckBox):
                values[name] = widget.isChecked()
            else:
                values[name] = widget.value()
        try:
            # keep the keys that have no widget here, such as the language
            settings.save(self.settings_path, {**settings.load(self.settings_path), **values})
        except OSError as exc:
            self.message.emit(tr("Settings not saved: {error}").format(error=exc))
        self.changed.emit(key)

    # -------------------------------------------------------------- Target
    def make_board(self) -> Board:
        return Board(self.pattern.currentData(), self.cols.value(), self.rows.value(),
                     self.square.value() / 1000, self.marker.value() / 1000,
                     self.dict_combo.currentText())

    def _export_board(self):
        try:
            svg = board_svg(self.make_board())
        except Exception as exc:  # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, tr("Invalid target"), str(exc))
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, tr("Save target"), "target.svg",
                                                        "SVG (*.svg)")
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(svg)
            self.message.emit(tr("Print at 100% (actual size) and check the side with a ruler"))
