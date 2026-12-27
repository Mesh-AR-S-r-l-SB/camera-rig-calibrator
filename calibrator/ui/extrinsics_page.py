"""Extrinsic calibration page: all the cameras live, shared views, poses and saving in the rig."""
from __future__ import annotations

import math
import time
from functools import partial

import numpy as np
from PySide6 import QtCore, QtWidgets

from ..extrinsics_session import TARGET_VIEWS, ExtrinsicsSession
from ..i18n import tr
from ..models import Extrinsics
from .session_page import SessionPage
from .video import VideoLabel
from .workers import CaptureWorker


class CameraTile(QtWidgets.QWidget):
    """Live image of one camera of the rig, with the thread that reads it."""

    frame_ready = QtCore.Signal(str, object, object)  # name, image, detection
    closed = QtCore.Signal(str)                       # name: the camera stopped by itself

    def __init__(self, name: str, session: ExtrinsicsSession):
        super().__init__()
        self.name = name
        self.session = session
        self.worker: CaptureWorker | None = None
        title = QtWidgets.QLabel(name)
        title.setTextFormat(QtCore.Qt.PlainText)
        title.setStyleSheet("font-weight:bold;")
        self.retry_btn = QtWidgets.QPushButton(tr("Retry"))
        self.retry_btn.clicked.connect(self.start)
        self.video = VideoLabel()
        self.video.setMinimumSize(200, 150)
        header = QtWidgets.QHBoxLayout()
        header.addWidget(title, 1)
        header.addWidget(self.retry_btn)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(header)
        layout.addWidget(self.video, 1)

    def start(self):
        """Opens the camera."""
        if self.worker:
            return
        self.retry_btn.hide()
        self.video.clear_frame()
        self.worker = CaptureWorker(partial(self.session.open_source, self.name),
                                    self.session.detect)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.ended.connect(self._on_ended)
        self.worker.start()

    def request_stop(self):
        """Asks the camera to close, without waiting for it."""
        if self.worker:
            self.worker.frame_ready.disconnect(self._on_frame)
            self.worker.ended.disconnect(self._on_ended)
            self.worker.stop()

    def wait(self):
        """Waits for the camera to be closed, after `request_stop`."""
        worker, self.worker = self.worker, None
        if worker:
            worker.wait()

    def _on_frame(self, image: np.ndarray, det):
        worker = self.worker
        if worker is None:  # image still queued after leaving the page
            return
        self.frame_ready.emit(self.name, image, det)
        worker.ack()

    def _on_ended(self, message: str):
        if self.worker:
            self.worker.wait()
            self.worker = None
        self.video.clear_frame(message or tr("Camera closed"))
        self.retry_btn.show()
        self.closed.emit(self.name)


class ExtrinsicsPage(SessionPage):
    """Finds where the cameras of the rig are, from a target shown to several of them at once."""

    left = QtCore.Signal()  # go back to the rig

    def __init__(self, session: ExtrinsicsSession):
        super().__init__(session, with_model=False)
        self.tiles: dict[str, CameraTile] = {}
        self._build_ui()

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        self.grid = QtWidgets.QGridLayout()

        self.poses_box = QtWidgets.QGroupBox()
        box = QtWidgets.QVBoxLayout(self.poses_box)
        self.origin_btn = QtWidgets.QPushButton()
        self.origin_btn.setCheckable(True)
        self.origin_btn.setToolTip(tr(
            "Place the target where the world starts, then press: x goes to the right of the "
            "print, y out of it, z towards its bottom"))
        self.origin_btn.clicked.connect(self._origin_clicked)
        box.addWidget(self.origin_btn)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            [tr("Name"), tr("Views"), tr("RMS (px)"), tr("Distance (mm)")])
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.table.setFocusPolicy(QtCore.Qt.NoFocus)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table.horizontalHeaderItem(3).setToolTip(
            tr("From the origin: check it with a ruler"))
        self.table.setMinimumHeight(180)
        box.addWidget(self.table)
        self.state = QtWidgets.QLabel()
        self.state.setWordWrap(True)
        box.addWidget(self.state)

        right = self._side_column(
            [], QtWidgets.QLabel(tr("Extrinsics")), [self.poses_box],
            tr("Save to the rig file (once every linked camera has {count} views)")
            .format(count=TARGET_VIEWS))

        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(self.grid, 1)
        layout.addWidget(right)
        self._update_ui()

    def _update_ui(self):
        """Shows the views collected and the poses found so far."""
        session = self.session
        self.poses_box.setTitle(tr("Poses · {count} views").format(count=len(session.views)))
        self.origin_btn.setChecked(session.setting_origin)
        self.origin_btn.setText(tr("Waiting for a still target…") if session.setting_origin
                                else tr("Set origin"))
        self.table.setRowCount(len(session.cameras))
        for row, name in enumerate(session.cameras):
            pose = session.poses.get(name)
            cells = [name, f"{session.view_count(name)} / {TARGET_VIEWS}", "–", "–"]
            position = ""
            if pose:
                cells[2] = f"{pose.rms:.2f}"
            if pose and session.origin is not None:
                cells[3] = f"{np.linalg.norm(pose.translation) * 1000:.1f}"
                position = "x {:.1f}  y {:.1f}  z {:.1f} mm".format(*pose.translation * 1000)
            for column, text in enumerate(cells):
                item = QtWidgets.QTableWidgetItem(text)
                item.setToolTip(position if column else name)
                self.table.setItem(row, column, item)
        super()._update_ui()

    def _show_state(self):
        session, poses = self.session, self.session.poses
        if not poses:
            self.state.setText(
                tr("Show the target to two or more cameras at a time") if session.origin is None
                else tr("The cameras that see the origin need more views shared with the others"))
            return
        total = sum(pose.views for pose in poses.values())
        text = tr("{used} / {total} detections used").format(
            used=total - sum(pose.rejected for pose in poses.values()), total=total)
        apart = [name for name in session.cameras if name not in poses]
        if apart:
            text += "\n" + tr("Not linked yet: {names}").format(names=", ".join(apart))
        if session.origin is None:
            text += "\n" + tr("Set the origin to be able to save")
        self.state.setText(text)

    # ----------------------------------------------------------- Settings
    def _board_applied(self, changed: bool, error: str):
        self.state.setText(tr("Invalid target: {error}").format(error=error) if error else "")
        if not error:
            self._show_state()
        if changed:
            self._update_ui()

    def _origin_clicked(self, checked: bool):
        self.session.setting_origin = checked
        self._update_ui()

    # ---------------------------------------------------------- Navigation
    def open(self):
        """Starts the calibration of the rig."""
        self.setup.reload()
        self.session.open()
        names = list(self.session.cameras)
        columns = math.ceil(math.sqrt(len(names)))
        for i, name in enumerate(names):
            tile = self.tiles[name] = CameraTile(name, self.session)
            tile.frame_ready.connect(self._on_frame)
            tile.closed.connect(self.session.forget)
            self.grid.addWidget(tile, i // columns, i % columns)
        self._apply_board()
        self._update_ui()
        for tile in self.tiles.values():
            tile.start()

    def _show_session(self):
        self._show_state()
        self._update_ui()

    def _leave(self):
        self._stop_capture()
        self.session.close()
        self.left.emit()

    def _discard_question(self) -> str:
        return tr("Leave without saving? The views collected will be lost.")

    def _saved_message(self) -> str:
        return tr("Extrinsics saved in the rig")

    def _stop_capture(self):
        for tile in self.tiles.values():  # all together: closing a camera can take a while
            tile.request_stop()
        for tile in self.tiles.values():
            tile.wait()
            self.grid.removeWidget(tile)
            tile.hide()
            tile.deleteLater()
        self.tiles.clear()

    # ------------------------------------------------------------- Capture
    def _on_frame(self, name: str, image: np.ndarray, det):
        try:
            self.tiles[name].video.show_bgr(self.session.render(name, image, det))
            added, message = self.session.add(name, image, det, time.monotonic())
        except Exception as exc:  # noqa: BLE001
            self.message.emit(tr("Error: {error}").format(error=exc))
            return
        self.message.emit(message)
        if added:
            self._show_state()
            self._update_ui()
            self._calibrate()

    # --------------------------------------------------------- Calibration
    def _calibration_failed(self, message: str):
        self.state.setText(message)

    def _calibration_done(self, result: dict[str, Extrinsics]):
        self._show_state()
        self._update_ui()
