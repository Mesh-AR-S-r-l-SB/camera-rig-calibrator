"""Calibration page: live preview, sample collection, result and saving in the rig."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PySide6 import QtCore, QtWidgets

from ..i18n import tr
from ..storage import camera_info, rig
from ..vision import calibration, samples
from ..vision.board import Board, Detection, Detector
from .intrinsics_view import IntrinsicsView
from .setup_panel import SetupPanel
from .video import VideoLabel, draw_detection, tint_coverage
from .workers import CalibrationThread, CaptureWorker


class CalibrationPage(QtWidgets.QWidget):
    """Calibrates one camera of the rig, from its live image."""

    left = QtCore.Signal(str)     # name of the camera: go back to the rig
    message = QtCore.Signal(str)  # for the status bar

    def __init__(self):
        super().__init__()
        self.db = samples.SampleDB()
        self.board: Board | None = None
        self.worker: CaptureWorker | None = None
        self.calib_thread: CalibrationThread | None = None
        self.calib: calibration.Calibration | None = None
        self.maps = None
        self.coverage: np.ndarray | None = None
        self.prev_corners: np.ndarray | None = None
        self.camera = ""          # rig camera being calibrated
        self.entry: dict = {}     # its data in the rig file
        self.rig_path = Path()    # the rig file it belongs to
        self.unsaved = False      # samples not yet saved to the rig
        self.from_file = False    # self.calib is the saved one, not from this session
        self.generation = 0       # changes when samples are reset
        self.stale = False        # some samples are not calibrated yet
        self._build_ui()

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        self.video = VideoLabel()
        side = QtWidgets.QVBoxLayout()

        self.setup = SetupPanel()
        self.setup.changed.connect(self._setting_changed)
        self.setup.message.connect(self.message)
        side.addWidget(self.setup)

        # Progress
        self.coverage_box = QtWidgets.QGroupBox()
        g = QtWidgets.QGridLayout(self.coverage_box)
        self.bars = []
        for i, name in enumerate(samples.PARAM_NAMES):
            bar = QtWidgets.QProgressBar(maximum=100, format=f"{tr(name)}  %p%")
            bar.setTextVisible(True)
            g.addWidget(bar, i // 2, i % 2)
            self.bars.append(bar)
        side.addWidget(self.coverage_box)

        self.undistort = QtWidgets.QCheckBox(tr("Rectified preview"), checked=True)
        self.undistort.toggled.connect(lambda _: self._rebuild_maps())
        self.alpha = QtWidgets.QSlider(QtCore.Qt.Horizontal, minimum=0, maximum=100)
        self.alpha.valueChanged.connect(lambda _: self._rebuild_maps())
        alpha_row = QtWidgets.QHBoxLayout()
        alpha_row.addWidget(self.undistort)
        alpha_row.addWidget(QtWidgets.QLabel(tr("Scale (alpha)")))
        alpha_row.addWidget(self.alpha)
        side.addLayout(alpha_row)

        self.intrinsics = IntrinsicsView()
        side.addWidget(self.intrinsics)
        side.addStretch(1)

        panel = QtWidgets.QWidget()
        panel.setLayout(side)
        scroll = QtWidgets.QScrollArea(widgetResizable=True)
        scroll.setWidget(panel)

        # Header and actions stay fixed, above and below the scrolling part
        header = QtWidgets.QHBoxLayout()
        self.back_btn = QtWidgets.QPushButton("← Rig")
        self.back_btn.clicked.connect(self._back)
        self.camera_label = QtWidgets.QLabel()
        self.camera_label.setTextFormat(QtCore.Qt.PlainText)
        self.camera_label.setStyleSheet("font-size:16px;font-weight:bold;")
        self.retry_btn = QtWidgets.QPushButton(tr("Retry"))
        self.retry_btn.clicked.connect(self._start_worker)
        header.addWidget(self.back_btn)
        header.addWidget(self.camera_label, 1)
        header.addWidget(self.retry_btn)

        buttons = QtWidgets.QHBoxLayout()
        self.reset_btn = QtWidgets.QPushButton(tr("Reset"))
        self.reset_btn.clicked.connect(self._restart)
        self.save_btn = QtWidgets.QPushButton(tr("SAVE"))
        self.save_btn.setToolTip(tr("Save to the rig file (once the 4 bars are at 100%)"))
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

        splitter = QtWidgets.QHBoxLayout(self)
        splitter.addWidget(self.video, 1)
        splitter.addWidget(right)
        self._update_ui()

    def _update_ui(self):
        full = all(v >= 1.0 for v in self.db.progress())
        ready = full and self.calib is not None and not self.from_file
        self.save_btn.setEnabled(ready)
        self.save_btn.setStyleSheet(
            "font-weight:bold;background:palette(highlight);"
            "color:palette(highlighted-text);" if ready else "")
        for bar, value in zip(self.bars, self.db.progress()):
            bar.setValue(int(value * 100))
        self.coverage_box.setTitle(tr("Coverage · {count} samples").format(count=len(self.db)))

    # ----------------------------------------------------------- Settings
    def _setting_changed(self, key: str):
        if key in ("model", "reject_outliers"):
            if self.db.samples:
                self.stale = True
                self._calibrate()
        elif key not in ("max_speed_px", "accept_all") and self.worker:
            self._apply_board()

    def _apply_board(self):
        """Applies the configured target; if it changed, the collected samples are void."""
        try:
            board = self.setup.make_board()
            Detector(board)  # validates the configuration
        except Exception as exc:  # noqa: BLE001
            board = None
            self.message.emit(tr("Invalid target: {error}").format(error=exc))
        if board != self.board:
            self.board = board
            self._restart()
        if self.worker:
            self.worker.board = board

    # ---------------------------------------------------------- Navigation
    def open(self, name: str, entry: dict, rig_path: Path):
        """Starts the calibration of a camera of the rig."""
        self.camera, self.entry, self.rig_path = name, entry, rig_path
        self.camera_label.setText(name)
        self.board = None
        self.undistort.setChecked(True)
        self._restart()
        self._start_worker()

    def _restart(self):
        """Resets the samples and goes back to the saved calibration, if any."""
        self._reset()
        if "camera_matrix" not in self.entry or rig.source_changed(self.entry):
            return
        try:
            self.calib = camera_info.from_camera_info(self.entry)
        except (KeyError, TypeError, ValueError):
            return
        self.from_file = True
        self.intrinsics.set_values(self.calib)
        self.intrinsics.set_state(tr("Calibration saved in the rig"))
        self._rebuild_maps()

    def _start_worker(self):
        if self.worker:
            return
        self.retry_btn.hide()
        self.video.clear_frame()
        self.message.emit(tr("Opening the camera…"))
        self.prev_corners = None
        width, height = rig.resolution(self.entry)
        self.worker = CaptureWorker(str(self.entry.get("source", "0")), width, height, None)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.ended.connect(self._on_ended)
        self._apply_board()
        self.worker.start()

    def _back(self):
        if not self._may_discard():
            return
        self._stop_worker()
        self._reset()
        self.left.emit(self.camera)

    def shutdown(self) -> bool:
        """Stops camera and calibration before closing; False if the user wants to stay."""
        if not self._may_discard():
            return False
        self._stop_worker()
        if self.calib_thread:
            self.calib_thread.wait(10000)
        return True

    def _may_discard(self) -> bool:
        """True if there are no unsaved samples, or the user accepts to lose them."""
        return not self.unsaved or QtWidgets.QMessageBox.question(
            self, tr("Unsaved data"),
            tr("Leave without saving? The samples of “{name}” will be lost.")
            .format(name=self.camera)
        ) == QtWidgets.QMessageBox.Yes

    def _stop_worker(self):
        worker, self.worker = self.worker, None
        if worker:
            worker.frame_ready.disconnect(self._on_frame)
            worker.ended.disconnect(self._on_ended)
            worker.stop()
            worker.wait()

    # ------------------------------------------------------------- Capture
    def _on_ended(self, message: str):
        if self.worker:
            self.worker.wait()
            self.worker = None
        self.video.clear_frame(message or tr("Camera closed"))
        self.message.emit(message or tr("Camera closed"))
        self.retry_btn.show()

    def _on_frame(self, frame: np.ndarray, det: Detection | None, board: Board | None):
        worker = self.worker
        if worker is None:  # frame still queued after leaving the page
            return
        try:
            # ignore a detection made with the previous target
            self._process(frame, det if board == self.board else None)
        except Exception as exc:  # noqa: BLE001
            self.message.emit(tr("Error: {error}").format(error=exc))
        worker.ack()

    def _process(self, frame: np.ndarray, det: Detection | None):
        view = frame.copy()
        if self.coverage is None or self.coverage.shape[:2] != frame.shape[:2]:
            self.coverage = np.zeros(frame.shape[:2], np.uint8)
        tint_coverage(view, self.coverage)
        message = tr("Target not detected") if self.board else tr("Invalid target")
        if det is not None:
            draw_detection(view, self.board, det)
            message = self._try_add(frame, det)
        else:
            self.prev_corners = None
        self.message.emit(message)
        if self.maps is not None and self.calib.image_size == (frame.shape[1], frame.shape[0]):
            view = cv2.remap(view, *self.maps, cv2.INTER_LINEAR)
        self.video.show_bgr(view)

    def _try_add(self, frame: np.ndarray, det: Detection) -> str:
        max_speed = self.setup.speed.value()
        pts = det.corners.reshape(-1, 2)
        prev, self.prev_corners = self.prev_corners, pts
        if max_speed > 0 and (
                prev is None or prev.shape != pts.shape
                or np.linalg.norm(pts - prev, axis=1).mean() > max_speed):
            return tr("Target detected - hold still")
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        added = self.db.add(self.board, det, gray, filter_similar=not self.setup.accept_all.isChecked())
        if not added:
            return tr("Target detected - pose already captured, move or tilt it")
        hull = cv2.convexHull(pts.astype(np.int32))
        cv2.fillConvexPoly(self.coverage, hull, 255)
        self.unsaved = self.stale = True
        self._update_ui()
        self._calibrate()
        return tr("Sample {count} captured").format(count=len(self.db))

    # --------------------------------------------------------- Calibration
    def _calibrate(self):
        """Calibrates on the current samples; if already running, restarts when it finishes."""
        if self.calib_thread or not self.stale or len(self.db) < 3:
            return
        self.stale = False
        self.calib_thread = CalibrationThread(
            self.generation, self.board, list(self.db.samples), self.db.image_size,
            self.setup.model.currentData(), self.setup.reject.isChecked())
        self.calib_thread.done.connect(self._calib_done)
        self.calib_thread.failed.connect(self._calib_failed)
        self.intrinsics.set_state(tr("Calibrating…"))
        self.calib_thread.start()

    def _finish_calib_thread(self) -> bool:
        """True if the result still refers to the current samples."""
        thread, self.calib_thread = self.calib_thread, None
        thread.wait()
        return thread.generation == self.generation

    def _calib_failed(self, message: str):
        if self._finish_calib_thread():
            self.intrinsics.set_state(tr("More varied views are needed to calibrate"))
            self.intrinsics.setToolTip(message)
        self._calibrate()

    def _calib_done(self, calib: calibration.Calibration, lin_err: float):
        if self._finish_calib_thread():
            self.calib, self.from_file = calib, False
            total = len(calib.used) + len(calib.rejected)
            self.intrinsics.set_values(calib, lin_err, f"{len(calib.used)} / {total}")
            self.intrinsics.set_state(tr("Calibration from the current samples"))
            self.intrinsics.setToolTip("")
            self._rebuild_maps()
            self._update_ui()
        self._calibrate()

    def _rebuild_maps(self):
        self.maps = None
        if self.calib and self.undistort.isChecked():
            try:
                self.maps = self.calib.rectify_maps(self.alpha.value() / 100)
            except cv2.error:
                pass  # calibration still too rough: preview left unrectified

    def _save(self):
        name = self.camera
        try:
            old = rig.load(self.rig_path)["cameras"].get(name, {})
            if "camera_matrix" in old and QtWidgets.QMessageBox.question(
                    self, tr("Camera already calibrated"),
                    tr("Replace the calibration of “{name}”?").format(name=name)
            ) != QtWidgets.QMessageBox.Yes:
                return
            entry = camera_info.camera_info(self.calib, name, self.alpha.value() / 100)
            entry["source"] = str(self.entry.get("source", "0"))
            entry["resolution"] = list(self.calib.image_size)
            entry["rms"] = self.calib.rms
            entry["calibrated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
            rig.put_camera(self.rig_path, name, {**old, **entry})
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(self, tr("Save failed"), str(exc))
            return
        self.unsaved = False
        self._back()
        self.message.emit(tr("Calibration of “{name}” saved in the rig").format(name=name))

    def _reset(self):
        self.db.clear()
        self.calib = self.maps = self.coverage = self.prev_corners = None
        self.unsaved = self.from_file = self.stale = False
        self.generation += 1
        self.intrinsics.clear()
        self.intrinsics.setToolTip("")
        self._update_ui()
