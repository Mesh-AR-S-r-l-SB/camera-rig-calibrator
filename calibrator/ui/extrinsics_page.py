"""Extrinsic calibration page: all the cameras live, shared views, poses and saving in the rig."""
from __future__ import annotations

import math
import time
from collections.abc import Callable
from functools import partial

import numpy as np
from PySide6 import QtCore, QtWidgets

from ..extrinsics_session import TARGET_VIEWS, ExtrinsicsSession
from ..i18n import tr
from ..models import Extrinsics
from .setup_panel import SetupPanel
from .video import VideoLabel
from .workers import CalibrationThread, CaptureWorker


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


class ExtrinsicsPage(QtWidgets.QWidget):
    """Finds where the cameras of the rig are, from a target shown to several of them at once."""

    left = QtCore.Signal()        # go back to the rig
    message = QtCore.Signal(str)  # for the status bar

    def __init__(self, session: ExtrinsicsSession):
        super().__init__()
        self.session = session
        self.tiles: dict[str, CameraTile] = {}
        self.calib_thread: CalibrationThread | None = None
        self._build_ui()

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        self.grid = QtWidgets.QGridLayout()
        side = QtWidgets.QVBoxLayout()

        self.setup = SetupPanel(self.session, with_model=False)
        self.setup.changed.connect(self._setting_changed)
        self.setup.message.connect(self.message)
        side.addWidget(self.setup)

        self.poses_box = QtWidgets.QGroupBox()
        box = QtWidgets.QVBoxLayout(self.poses_box)
        self.reference = QtWidgets.QComboBox()
        self.reference.setToolTip(tr("The poses are given in the frame of this camera"))
        self.reference.activated.connect(self._reference_changed)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel(tr("Reference camera")))
        row.addWidget(self.reference, 1)
        box.addLayout(row)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            [tr("Name"), tr("Views"), tr("RMS (px)"), tr("Distance (mm)")])
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.table.setFocusPolicy(QtCore.Qt.NoFocus)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table.horizontalHeaderItem(3).setToolTip(
            tr("From the reference camera: check it with a ruler"))
        self.table.setMinimumHeight(180)
        box.addWidget(self.table)
        self.state = QtWidgets.QLabel()
        self.state.setWordWrap(True)
        box.addWidget(self.state)
        side.addWidget(self.poses_box)
        side.addStretch(1)

        panel = QtWidgets.QWidget()
        panel.setLayout(side)
        scroll = QtWidgets.QScrollArea(widgetResizable=True)
        scroll.setWidget(panel)

        header = QtWidgets.QHBoxLayout()
        self.back_btn = QtWidgets.QPushButton("← Rig")
        self.back_btn.clicked.connect(self._back)
        title = QtWidgets.QLabel(tr("Extrinsics"))
        title.setStyleSheet("font-size:16px;font-weight:bold;")
        header.addWidget(self.back_btn)
        header.addWidget(title, 1)

        buttons = QtWidgets.QHBoxLayout()
        self.reset_btn = QtWidgets.QPushButton(tr("Reset"))
        self.reset_btn.clicked.connect(self._restart)
        self.save_btn = QtWidgets.QPushButton(tr("SAVE"))
        self.save_btn.setToolTip(
            tr("Save to the rig file (once every linked camera has {count} views)")
            .format(count=TARGET_VIEWS))
        self.save_btn.clicked.connect(self._save)
        buttons.addWidget(self.reset_btn)
        buttons.addWidget(self.save_btn, 1)

        right = QtWidgets.QWidget()
        right.setFixedWidth(420)
        column = QtWidgets.QVBoxLayout(right)
        column.setContentsMargins(0, 0, 0, 0)
        column.addLayout(header)
        column.addWidget(scroll, 1)
        column.addLayout(buttons)

        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(self.grid, 1)
        layout.addWidget(right)
        self._update_ui()

    def _update_ui(self):
        """Shows the views collected and the poses found so far."""
        session = self.session
        self.poses_box.setTitle(tr("Poses · {count} views").format(count=len(session.views)))
        self.table.setRowCount(len(session.cameras))
        for row, name in enumerate(session.cameras):
            pose = session.poses.get(name)
            cells = [name, f"{session.view_count(name)} / {TARGET_VIEWS}", "–", "–"]
            position = ""
            if pose:
                cells[2:] = [f"{pose.rms:.2f}", f"{np.linalg.norm(pose.translation) * 1000:.1f}"]
                position = "x {:.1f}  y {:.1f}  z {:.1f} mm".format(*pose.translation * 1000)
            for column, text in enumerate(cells):
                item = QtWidgets.QTableWidgetItem(text)
                item.setToolTip(position if column else name)
                self.table.setItem(row, column, item)
        ready = session.ready
        self.save_btn.setEnabled(ready)
        self.save_btn.setStyleSheet(
            "font-weight:bold;background:palette(highlight);"
            "color:palette(highlighted-text);" if ready else "")

    def _show_state(self):
        poses = self.session.poses
        if not poses:
            self.state.setText(tr("Show the target to two or more cameras at a time"))
            return
        total = sum(pose.views for pose in poses.values())
        text = tr("{used} / {total} detections used").format(
            used=total - sum(pose.rejected for pose in poses.values()), total=total)
        apart = [name for name in self.session.cameras if name not in poses]
        if apart:
            text += "\n" + tr("Not linked yet: {names}").format(names=", ".join(apart))
        self.state.setText(text)

    # ----------------------------------------------------------- Settings
    def _setting_changed(self, key: str):
        if key == "reject_outliers":
            self.session.invalidate()
            self._calibrate()
        elif key not in ("model", "max_speed_px", "accept_all"):
            self._apply_board()

    def _apply_board(self):
        """Applies the configured target; if it changed, the collected views are void."""
        changed, error = self.session.update_board()
        if error:
            self.message.emit(tr("Invalid target: {error}").format(error=error))
        self.state.setText(tr("Invalid target: {error}").format(error=error) if error else "")
        if not error:
            self._show_state()
        if changed:
            self._update_ui()

    def _reference_changed(self):
        self.session.set_reference(self.reference.currentText())
        self._show_state()
        self._update_ui()
        self._calibrate()

    # ---------------------------------------------------------- Navigation
    def open(self):
        """Starts the calibration of the rig."""
        self.setup.reload()
        self.session.open()
        names = list(self.session.cameras)
        self.reference.clear()
        self.reference.addItems(names)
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

    def _restart(self):
        """Drops the views and starts again."""
        self.session.reset()
        self._show_state()
        self._update_ui()

    def _back(self):
        if self._may_discard():
            self._leave()

    def _leave(self):
        self._stop_cameras()
        self.session.close()
        self.left.emit()

    def shutdown(self) -> bool:
        """Stops cameras and calibration before closing; False if the user wants to stay."""
        if not self._may_discard():
            return False
        self._stop_cameras()
        if self.calib_thread:
            self.calib_thread.wait(10000)
        return True

    def _may_discard(self) -> bool:
        """True if there are no unsaved views, or the user accepts to lose them."""
        return not self.session.unsaved or QtWidgets.QMessageBox.question(
            self, tr("Unsaved data"), tr("Leave without saving? The views collected will be lost.")
        ) == QtWidgets.QMessageBox.Yes

    def _stop_cameras(self):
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
            self._update_ui()
            self._calibrate()

    # --------------------------------------------------------- Calibration
    def _calibrate(self):
        """Calibrates on the current views; if already running, restarts when it finishes."""
        job = None if self.calib_thread else self.session.next_job()
        if job is None:
            return
        self.calib_thread = CalibrationThread(job)
        self.calib_thread.done.connect(self._calib_done)
        self.calib_thread.failed.connect(self._calib_failed)
        self.calib_thread.start()

    def _finish_calib_thread(self) -> Callable:
        """Waits for the thread and returns the job it has done."""
        thread, self.calib_thread = self.calib_thread, None
        thread.wait()
        return thread.job

    def _calib_failed(self, message: str):
        if self._finish_calib_thread() is self.session.job:
            self.state.setText(message)
        self._calibrate()

    def _calib_done(self, poses: dict[str, Extrinsics]):
        if self.session.accept(self._finish_calib_thread(), poses):
            self._show_state()
            self._update_ui()
        self._calibrate()

    def _save(self):
        missing = self.session.missing
        if missing and QtWidgets.QMessageBox.question(
                self, tr("Cameras without a pose"),
                tr("These cameras will have no extrinsics: {names}. Save anyway?")
                .format(names=", ".join(missing))) != QtWidgets.QMessageBox.Yes:
            return
        try:
            self.session.save()
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(self, tr("Save failed"), str(exc))
            return
        self._leave()
        self.message.emit(tr("Extrinsics saved in the rig"))
