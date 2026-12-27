"""Calibration page: live preview, sample collection, result and saving in the rig."""
from __future__ import annotations

import cv2
import numpy as np
from PySide6 import QtCore, QtWidgets

from ..i18n import tr
from ..session import CalibrationSession
from ..storage.rig import Camera, RigStore
from ..storage.settings import Settings
from ..vision import calibration, samples
from ..vision.board import Board, Detection
from ..vision.calibration import CalibrationResult
from .intrinsics_view import IntrinsicsView
from .setup_panel import SetupPanel
from .video import VideoLabel, draw_detection, tint_coverage
from .workers import CalibrationThread, CaptureWorker


class CalibrationPage(QtWidgets.QWidget):
    """Calibrates one camera of the rig, from its live image."""

    left = QtCore.Signal(str)     # name of the camera: go back to the rig
    message = QtCore.Signal(str)  # for the status bar

    def __init__(self, store: RigStore, settings: Settings):
        super().__init__()
        self.store = store
        self.settings = settings
        self.session = CalibrationSession(settings=settings)
        self.worker: CaptureWorker | None = None
        self.calib_thread: CalibrationThread | None = None
        self.maps = None          # rectification of the preview
        self._build_ui()

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        self.video = VideoLabel()
        side = QtWidgets.QVBoxLayout()

        self.setup = SetupPanel(self.settings)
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
        ready = self.session.ready
        self.save_btn.setEnabled(ready)
        self.save_btn.setStyleSheet(
            "font-weight:bold;background:palette(highlight);"
            "color:palette(highlighted-text);" if ready else "")
        for bar, value in zip(self.bars, self.session.db.progress()):
            bar.setValue(int(value * 100))
        self.coverage_box.setTitle(
            tr("Coverage · {count} samples").format(count=len(self.session.db)))

    # ----------------------------------------------------------- Settings
    def _setting_changed(self, key: str):
        if key in ("model", "reject_outliers"):
            self.session.invalidate()
            self._calibrate()
        elif key not in ("max_speed_px", "accept_all") and self.worker:
            self._apply_board()

    def _apply_board(self):
        """Applies the configured target; if it changed, the collected samples are void."""
        changed, error = self.session.update_board()
        if error:
            self.message.emit(tr("Invalid target: {error}").format(error=error))
        if changed:
            self._show_session()
        if self.worker:
            self.worker.board = self.session.board

    # ---------------------------------------------------------- Navigation
    def open(self, name: str, camera: Camera):
        """Starts the calibration of a camera of the rig."""
        self.session = CalibrationSession(name, camera, self.settings)
        self.camera_label.setText(name)
        self.undistort.setChecked(True)
        self._show_session()
        self._start_worker()

    def _restart(self):
        """Drops the samples and shows the saved calibration again."""
        self.session.reset()
        self._show_session()

    def _show_session(self):
        """Aligns the panel with a session just opened or reset."""
        self.intrinsics.clear()
        self.intrinsics.setToolTip("")
        if self.session.calib:
            self.intrinsics.set_values(self.session.calib)
            self.intrinsics.set_state(tr("Calibration saved in the rig"))
        self._rebuild_maps()
        self._update_ui()

    def _start_worker(self):
        if self.worker:
            return
        self.retry_btn.hide()
        self.video.clear_frame()
        self.message.emit(tr("Opening the camera…"))
        camera = self.session.camera
        self.worker = CaptureWorker(camera.source, *camera.resolution, None)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.ended.connect(self._on_ended)
        self._apply_board()
        self.worker.start()

    def _back(self):
        if not self._may_discard():
            return
        self._stop_worker()
        name = self.session.name
        self.session = CalibrationSession(settings=self.settings)
        self._show_session()
        self.left.emit(name)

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
        return not self.session.unsaved or QtWidgets.QMessageBox.question(
            self, tr("Unsaved data"),
            tr("Leave without saving? The samples of “{name}” will be lost.")
            .format(name=self.session.name)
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
            self._process(frame, det if board == self.session.board else None)
        except Exception as exc:  # noqa: BLE001
            self.message.emit(tr("Error: {error}").format(error=exc))
        worker.ack()

    def _process(self, frame: np.ndarray, det: Detection | None):
        session = self.session
        view = frame.copy()
        tint_coverage(view, session.coverage_for(frame.shape[:2]))
        if det is not None:
            draw_detection(view, session.board, det)
        added, message = session.add(frame, det)
        if added:
            self._update_ui()
            self._calibrate()
        self.message.emit(message)
        if self.maps is not None and session.calib.image_size == (frame.shape[1], frame.shape[0]):
            view = cv2.remap(view, *self.maps, cv2.INTER_LINEAR)
        self.video.show_bgr(view)

    # --------------------------------------------------------- Calibration
    def _calibrate(self):
        """Calibrates on the current samples; if already running, restarts when it finishes."""
        job = None if self.calib_thread else self.session.next_job()
        if job is None:
            return
        self.calib_thread = CalibrationThread(self.session.token, job)
        self.calib_thread.done.connect(self._calib_done)
        self.calib_thread.failed.connect(self._calib_failed)
        self.intrinsics.set_state(tr("Calibrating…"))
        self.calib_thread.start()

    def _finish_calib_thread(self) -> object:
        """Waits for the thread and returns the token of the samples it worked on."""
        thread, self.calib_thread = self.calib_thread, None
        thread.wait()
        return thread.token

    def _calib_failed(self, message: str):
        if self._finish_calib_thread() is self.session.token:
            self.intrinsics.set_state(tr("More varied views are needed to calibrate"))
            self.intrinsics.setToolTip(message)
        self._calibrate()

    def _calib_done(self, result: CalibrationResult):
        if self.session.accept(self._finish_calib_thread(), result):
            total = len(result.used) + len(result.rejected)
            self.intrinsics.set_values(result.intrinsics, result.linear_error,
                                       f"{len(result.used)} / {total}")
            self.intrinsics.set_state(tr("Calibration from the current samples"))
            self.intrinsics.setToolTip("")
            self._rebuild_maps()
            self._update_ui()
        self._calibrate()

    def _rebuild_maps(self):
        self.maps = None
        if self.session.calib and self.undistort.isChecked():
            try:
                self.maps = calibration.rectify_maps(self.session.calib,
                                                     self.alpha.value() / 100)
            except cv2.error:
                pass  # calibration still too rough: preview left unrectified

    def _save(self):
        name = self.session.name
        try:
            old = self.store.cameras.get(name, Camera())
            if (old.is_calibrated or old.error) and QtWidgets.QMessageBox.question(
                    self, tr("Camera already calibrated"),
                    tr("Replace the calibration of “{name}”?").format(name=name)
            ) != QtWidgets.QMessageBox.Yes:
                return
            self.store.put(name, self.session.calibrated_camera(old, self.alpha.value() / 100))
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(self, tr("Save failed"), str(exc))
            return
        self.session.unsaved = False
        self._back()
        self.message.emit(tr("Calibration of “{name}” saved in the rig").format(name=name))
