"""Panel with the current calibration values."""
from __future__ import annotations

import math

from PySide6 import QtCore, QtWidgets

from ..i18n import tr
from ..models import Intrinsics, Model

COEFFS = {
    Model.PLUMB_BOB: ("k1", "k2", "p1", "p2", "k3"),
    Model.RATIONAL_POLYNOMIAL: ("k1", "k2", "p1", "p2", "k3", "k4", "k5", "k6"),
    Model.EQUIDISTANT: ("k1", "k2", "k3", "k4"),
}


def _rms_color(rms: float) -> str:
    """Green, orange or red according to the reprojection error."""
    return "#43a047" if rms < 0.5 else "#fb8c00" if rms < 1.0 else "#e53935"


def _value(caption: str) -> tuple[QtWidgets.QVBoxLayout, QtWidgets.QLabel]:
    """Small caption with the value below."""
    title = QtWidgets.QLabel(caption)
    title.setStyleSheet("color:gray;font-size:11px;")
    value = QtWidgets.QLabel("—")
    value.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
    value.setStyleSheet("font-size:14px;")
    box = QtWidgets.QVBoxLayout()
    box.setSpacing(0)
    box.addWidget(title)
    box.addWidget(value)
    return box, value


class IntrinsicsView(QtWidgets.QGroupBox):
    """Errors, camera matrix and distortion coefficients."""

    def __init__(self):
        super().__init__(tr("Intrinsics"))
        layout = QtWidgets.QVBoxLayout(self)
        self.state = QtWidgets.QLabel(wordWrap=True)
        layout.addWidget(self.state)

        summary = QtWidgets.QHBoxLayout()
        box, self.rms = _value(tr("RMS reprojection"))
        summary.addLayout(box, 1)
        box, self.linear = _value(tr("Linearity error"))
        summary.addLayout(box, 1)
        box, self.views = _value(tr("Views used"))
        summary.addLayout(box, 1)
        layout.addLayout(summary)

        grid = QtWidgets.QGridLayout()
        self.matrix = []
        for i, caption in enumerate(("fx", "fy", "cx", "cy")):
            box, value = _value(caption)
            grid.addLayout(box, 0, i)
            self.matrix.append(value)
        self.coeffs = []
        for i in range(8):
            box, value = _value("")
            grid.addLayout(box, 1 + i // 4, i % 4)
            self.coeffs.append((box.itemAt(0).widget(), value))
        layout.addLayout(grid)
        self.clear()

    def clear(self):
        self.set_state(tr("Waiting for samples"))
        for label in (self.rms, self.linear, self.views, *self.matrix):
            label.setText("—")
        self.rms.setStyleSheet("font-size:22px;font-weight:bold;")
        for caption, value in self.coeffs:
            caption.hide()
            value.hide()

    def set_state(self, text: str):
        self.state.setText(text)

    def set_values(self, intrinsics: Intrinsics):
        """Shows a calibration, with how it went if it has just been made."""
        rms = math.nan if intrinsics.rms is None else intrinsics.rms
        self.rms.setText(f"{rms:.3f} px" if math.isfinite(rms) else "—")
        self.rms.setStyleSheet(f"font-size:22px;font-weight:bold;color:{_rms_color(rms)};")
        linear = intrinsics.linear_error
        self.linear.setText(f"{linear:.3f} px" if math.isfinite(linear) else "—")
        used = intrinsics.views - len(intrinsics.rejected)
        self.views.setText(f"{used} / {intrinsics.views}" if intrinsics.views else "—")
        K = intrinsics.K
        for label, v in zip(self.matrix, (K[0, 0], K[1, 1], K[0, 2], K[1, 2])):
            label.setText(f"{v:.1f}")
        names = COEFFS.get(intrinsics.model, ())
        for i, (caption, value) in enumerate(self.coeffs):
            used = i < min(len(names), intrinsics.distortion_coefficients.size)
            caption.setVisible(used)
            value.setVisible(used)
            if used:
                caption.setText(names[i])
                value.setText(f"{intrinsics.distortion_coefficients.flat[i]:.4f}")
