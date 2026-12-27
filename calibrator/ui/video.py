"""Camera preview, and what is drawn over the frames."""
from __future__ import annotations

import cv2
import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..i18n import tr
from ..storage.models import Pattern
from ..vision.board import Board, Detection


class VideoLabel(QtWidgets.QLabel):
    """Shows the frames, scaled to the available space."""

    def __init__(self):
        super().__init__()
        self.setAlignment(QtCore.Qt.AlignCenter)
        self.setMinimumSize(480, 360)
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Ignored)
        self.setStyleSheet("background:#09090b;color:#9f9fa9;")
        self.clear_frame()

    def clear_frame(self, text: str | None = None):
        self._pix: QtGui.QPixmap | None = None
        self.setText(text or tr("Opening the camera…"))

    def show_bgr(self, bgr: np.ndarray):
        rgb = np.ascontiguousarray(bgr[:, :, ::-1])
        h, w = rgb.shape[:2]
        self._pix = QtGui.QPixmap.fromImage(
            QtGui.QImage(rgb.data, w, h, 3 * w, QtGui.QImage.Format_RGB888).copy())
        self._refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh()

    def _refresh(self):
        if self._pix:
            self.setPixmap(self._pix.scaled(self.size(), QtCore.Qt.KeepAspectRatio,
                                            QtCore.Qt.SmoothTransformation))


def tint_coverage(view: np.ndarray, coverage: np.ndarray):
    """Shades in green the areas of the frame where samples have been taken."""
    covered = coverage > 0
    view[covered] = (0.75 * view[covered] + 0.25 * np.array((0, 200, 0))).astype(np.uint8)


def draw_detection(view: np.ndarray, board: Board, det: Detection):
    """Marks on the frame the points found on the target."""
    if board.pattern != Pattern.CHARUCO and len(det.ids) == board.cols * board.rows:
        cv2.drawChessboardCorners(view, (board.cols, board.rows), det.corners, True)
    else:
        for x, y in det.corners.reshape(-1, 2):
            cv2.circle(view, (int(x), int(y)), 4, (0, 255, 255), -1, cv2.LINE_AA)
