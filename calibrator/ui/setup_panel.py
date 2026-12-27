"""Target and calibration options, remembered between runs."""
from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtWidgets

from ..extrinsics_session import ExtrinsicsSession
from ..i18n import tr
from ..models import ArucoDict, Model, Pattern
from ..session import CalibrationSession


class SetupPanel(QtWidgets.QWidget):
    """Target description and calibration options."""

    changed = QtCore.Signal(str)  # key of the modified setting
    message = QtCore.Signal(str)  # for the status bar

    def __init__(self, session: CalibrationSession | ExtrinsicsSession, with_model: bool = True):
        super().__init__()
        self.session = session
        self.settings = session.settings
        self._loading = False
        self._build_ui()
        self.options.setRowVisible(self.model, with_model)
        self._load_settings()
        self._connect_settings()

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Target
        tgt = QtWidgets.QGroupBox(tr("Target"))
        f = QtWidgets.QFormLayout(tgt)
        self.pattern = QtWidgets.QComboBox()
        for pattern in Pattern:
            self.pattern.addItem(tr(pattern.label), pattern)
        self.pattern.currentIndexChanged.connect(self._pattern_changed)
        self.cols = QtWidgets.QSpinBox(minimum=3, maximum=60)
        self.rows = QtWidgets.QSpinBox(minimum=3, maximum=60)
        self.square = QtWidgets.QDoubleSpinBox(decimals=2, minimum=0.1, maximum=2000,
                                               suffix=" mm")
        self.marker = QtWidgets.QDoubleSpinBox(decimals=2, minimum=0.1, maximum=2000,
                                               suffix=" mm")
        self.dict_combo = QtWidgets.QComboBox()
        for dictionary in ArucoDict:
            self.dict_combo.addItem(dictionary, dictionary)
        gen = QtWidgets.QPushButton("SVG…")
        gen.setToolTip(tr("Generate a printable target (SVG)"))
        gen.clicked.connect(self._export_target)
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
        f = self.options = QtWidgets.QFormLayout(opt)
        self.model = QtWidgets.QComboBox()
        for model in Model:
            self.model.addItem(tr(model.label), model)
        self.accept_all = QtWidgets.QCheckBox(tr("Accept every view (no diversity filter)"))
        self.reject = QtWidgets.QCheckBox(tr("Automatically reject outlier views"))
        self.speed = QtWidgets.QDoubleSpinBox(decimals=1, minimum=0, maximum=100,
                                              suffix=" px")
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
        names = {Pattern.CHARUCO: tr("Squares"), Pattern.CHESSBOARD: tr("Inner corners")}
        self.grid_label.setText(names.get(pattern, tr("Circles")))
        self.cols.setToolTip(tr("Horizontal (columns)"))
        self.rows.setToolTip(tr("Vertical (rows)"))
        charuco = pattern == Pattern.CHARUCO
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

    def _value(self, key: str):
        widget = self._setting_widgets()[key]
        if isinstance(widget, QtWidgets.QComboBox):
            return widget.currentData()
        if isinstance(widget, QtWidgets.QCheckBox):
            return widget.isChecked()
        return widget.value()

    def reload(self):
        """Shows the settings again: another panel may have changed them."""
        self._loading = True
        try:
            self._load_settings()
        finally:
            self._loading = False

    def _load_settings(self):
        for key, widget in self._setting_widgets().items():
            value = getattr(self.settings, key)
            if isinstance(widget, QtWidgets.QComboBox):
                widget.setCurrentIndex(widget.findData(value))
            elif isinstance(widget, QtWidgets.QCheckBox):
                widget.setChecked(value)
            else:
                widget.setValue(value)
        # The settings are what is used: they must match what is shown, clamped or rounded
        for key in self._setting_widgets():
            setattr(self.settings, key, type(getattr(self.settings, key))(self._value(key)))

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
        if self._loading:
            return
        values = {name: self._value(name) for name in self._setting_widgets()}
        try:
            self.settings.update(**values)
        except OSError as exc:
            self.message.emit(tr("Settings not saved: {error}").format(error=exc))
        self.changed.emit(key)

    # -------------------------------------------------------------- Target
    def _export_target(self):
        """Saves the configured target as a file to print."""
        try:
            svg = self.session.target_svg()
        except Exception as exc:  # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, tr("Invalid target"), str(exc))
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, tr("Save target"), "target.svg",
                                                        "SVG (*.svg)")
        if path:
            Path(path).write_text(svg, encoding="utf-8")
            self.message.emit(tr("Print at 100% (actual size) and check the side with a ruler"))
