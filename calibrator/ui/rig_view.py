"""3D view of the rig: the world frame and where the cameras are in it."""
from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..i18n import tr
from ..storage.rig import Camera

_AXES = (("x", "#e5484d"), ("y", "#46a758"), ("z", "#3e8ee8"))  # one per world axis
_START = (math.radians(35), math.radians(25))  # azimuth and elevation of the first look
_MAX_ELEVATION = math.radians(89)


def _nice_step(length: float) -> float:
    """The largest of 1, 2, 5 times a power of ten not above `length`."""
    power = 10 ** math.floor(math.log10(length))
    return max(m * power for m in (1, 2, 5) if m * power <= length * (1 + 1e-9))


class RigView(QtWidgets.QWidget):
    """The cameras with a pose, drawn around the origin: drag to turn, wheel to zoom.

    y is up, as with the target of the origin lying on the floor.
    """

    def __init__(self):
        super().__init__()
        self.cameras: dict[str, Camera] = {}
        self.azimuth, self.elevation = _START
        self.zoom = 1.0
        self._drag: QtCore.QPointF | None = None  # where the mouse was, while turning
        self.setMinimumHeight(240)
        self.setCursor(QtCore.Qt.OpenHandCursor)

    def show_cameras(self, cameras: Mapping[str, Camera]):
        """Draws the cameras of the rig that have a pose; the others are left out."""
        self.cameras = {
            name: c for name, c in cameras.items()
            if c.has_valid_intrinsics and c.extrinsics is not None
            and c.extrinsics.rotation is not None and c.extrinsics.translation is not None}
        self.update()

    # --------------------------------------------------------------- Mouse
    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self._drag = event.position()
            self.setCursor(QtCore.Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self._drag is None:
            return
        delta, self._drag = event.position() - self._drag, event.position()
        self.azimuth -= delta.x() * 0.01
        self.elevation = max(-_MAX_ELEVATION,
                             min(_MAX_ELEVATION, self.elevation + delta.y() * 0.01))
        self.update()

    def mouseReleaseEvent(self, event):
        self._drag = None
        self.setCursor(QtCore.Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self, event):
        """Goes back to the first look."""
        self.azimuth, self.elevation = _START
        self.zoom = 1.0
        self.update()

    def wheelEvent(self, event):
        self.zoom = max(0.2, min(10.0, self.zoom * 1.15 ** (event.angleDelta().y() / 120)))
        self.update()

    # ------------------------------------------------------------- Drawing
    def _projection(self, center: np.ndarray, radius: float):
        """Function giving the point of the widget where a point of the world is drawn."""
        sa, ca = math.sin(self.azimuth), math.cos(self.azimuth)
        se, ce = math.sin(self.elevation), math.cos(self.elevation)
        toward = np.array([ce * sa, se, ce * ca])  # from the center to the eye
        right = np.array([ca, 0, -sa])
        axes = np.array([right, np.cross(toward, right), toward])
        eye = 5 * radius  # distance of the eye, for a mild perspective
        scale = 0.37 * min(self.width(), self.height()) / radius * self.zoom

        def project(point) -> QtCore.QPointF:
            x, y, depth = axes @ (np.asarray(point) - center)
            k = scale * eye / max(eye - depth, 0.1 * radius)
            return QtCore.QPointF(self.width() / 2 + x * k, self.height() / 2 - y * k)

        return project

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        palette = self.palette()
        painter.fillRect(self.rect(), palette.base())
        if not self.cameras:
            return
        positions = np.array([c.extrinsics.translation for c in self.cameras.values()])
        # The origin and the cameras, with the floor under them, fill the view
        points = np.vstack([positions, positions * [1, 0, 1], np.zeros(3)])
        center = (points.min(axis=0) + points.max(axis=0)) / 2
        radius = max(float(np.linalg.norm(points - center, axis=1).max()), 0.05)
        project = self._projection(center, radius)

        def line(a, b, color, width: float = 1.0, style=QtCore.Qt.SolidLine):
            painter.setPen(QtGui.QPen(color, width, style))
            painter.drawLine(project(a), project(b))

        text, muted = palette.windowText().color(), palette.mid().color()
        step = self._draw_floor(line, center, radius)
        for i, (label, color) in enumerate(_AXES):
            tip = np.eye(3)[i] * radius * 0.45
            line(np.zeros(3), tip, QtGui.QColor(color), 2.5)
            painter.drawText(project(tip * 1.12), label)

        size = radius * 0.16  # depth of the drawn cameras: not to scale
        for name, camera in self.cameras.items():
            pose, intrinsics = camera.extrinsics, camera.intrinsics
            width, height = intrinsics.image_size
            pixels = np.array([[0, 0, 1], [width, 0, 1], [width, height, 1], [0, height, 1],
                               [width * 0.35, 0, 1], [width / 2, -height * 0.25, 1],
                               [width * 0.65, 0, 1]], dtype=float)
            corners = pixels @ np.linalg.inv(intrinsics.K).T * size
            corners = corners @ pose.rotation.T + pose.translation
            eye, image, top = pose.translation, corners[:4], corners[4:]
            line(eye, eye * [1, 0, 1], muted, style=QtCore.Qt.DashLine)  # height over the floor
            accent = palette.highlight().color()
            for a, b in zip(image, np.roll(image, -1, axis=0)):
                line(eye, a, accent, 1.5)
                line(a, b, accent, 1.5)
            painter.setBrush(accent)  # the mark on the upper side of the image
            painter.setPen(QtCore.Qt.NoPen)
            painter.drawPolygon(QtGui.QPolygonF([project(p) for p in top]))
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.setPen(text)
            distance = np.linalg.norm(pose.translation) * 1000
            painter.drawText(project(eye) + QtCore.QPointF(8, -8), f"{name} · {distance:.0f} mm")

        painter.setPen(muted)
        painter.drawText(self.rect().adjusted(10, 8, -10, -8), QtCore.Qt.AlignLeft | QtCore.Qt.AlignBottom,
                         tr("Grid: {step} mm").format(step=f"{step * 1000:g}"))

    def _draw_floor(self, line, center: np.ndarray, radius: float) -> float:
        """Grid on the plane y = 0, under the cameras; returns the side of its squares, metres."""
        step = _nice_step(radius / 3)
        color = self.palette().mid().color()
        color.setAlpha(90)
        low = np.floor((center - radius) / step).astype(int)
        high = np.ceil((center + radius) / step).astype(int)
        for i in range(low[0], high[0] + 1):
            line([i * step, 0, low[2] * step], [i * step, 0, high[2] * step], color)
        for i in range(low[2], high[2] + 1):
            line([low[0] * step, 0, i * step], [high[0] * step, 0, i * step], color)
        return step
