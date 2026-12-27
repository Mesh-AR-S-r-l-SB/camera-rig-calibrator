"""Intrinsics page: live preview, sample collection, result and saving in the rig."""
from __future__ import annotations

import time
from functools import partial

import numpy as np
from PySide6 import QtCore, QtWidgets

from ..i18n import tr
from ..intrinsics_session import IntrinsicsSession
from ..models import Intrinsics
from .intrinsics_view import IntrinsicsView
from .session_page import SessionPage
from .video import VideoLabel
from .workers import CaptureWorker


class IntrinsicsPage(SessionPage):
    """Calibrates one camera of the rig, from its live image."""

    left = QtCore.Signal(str)  # name of the camera: go back to the rig

    def __init__(self, session: IntrinsicsSession):
        super().__init__(session)
        self.worker: CaptureWorker | None = None
        self._build_ui()

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        self.video = VideoLabel()

        # Progress
        self.coverage_box = QtWidgets.QGroupBox()
        g = QtWidgets.QGridLayout(self.coverage_box)
        self.bars = []
        for i, name in enumerate(self.session.db.progress()):
            bar = QtWidgets.QProgressBar(maximum=100, format=f"{tr(name)}  %p%")
            bar.setTextVisible(True)
            g.addWidget(bar, i // 2, i % 2)
            self.bars.append(bar)

        self.undistort = QtWidgets.QCheckBox(tr("Rectified preview"), checked=True)
        self.undistort.toggled.connect(lambda _: self._rectify())
        self.alpha = QtWidgets.QSlider(QtCore.Qt.Horizontal, minimum=0, maximum=100)
        self.alpha.valueChanged.connect(lambda _: self._rectify())
        alpha_row = QtWidgets.QHBoxLayout()
        alpha_row.addWidget(self.undistort)
        alpha_row.addWidget(QtWidgets.QLabel(tr("Scale (alpha)")))
        alpha_row.addWidget(self.alpha)

        self.intrinsics = IntrinsicsView()

        self.camera_label = QtWidgets.QLabel()
        self.camera_label.setTextFormat(QtCore.Qt.PlainText)
        self.retry_btn = QtWidgets.QPushButton(tr("Retry"))
        self.retry_btn.clicked.connect(self._start_worker)
        right = self._side_column(
            [self.retry_btn], self.camera_label,
            [self.coverage_box, alpha_row, self.intrinsics],
            tr("Save to the rig file (once the 4 bars are at 100%)"))

        splitter = QtWidgets.QHBoxLayout(self)
        splitter.addWidget(self.video, 1)
        splitter.addWidget(right)
        self._update_ui()

    def _update_ui(self):
        super()._update_ui()
        for bar, value in zip(self.bars, self.session.db.progress().values()):
            bar.setValue(int(value * 100))
        self.coverage_box.setTitle(
            tr("Coverage · {count} samples").format(count=len(self.session.db)))

    # ----------------------------------------------------------- Settings
    def _capturing(self) -> bool:
        return self.worker is not None

    def _board_applied(self, changed: bool, error: str):
        if changed:
            self._show_session()

    # ---------------------------------------------------------- Navigation
    def open(self, name: str):
        """Starts the calibration of a camera of the rig."""
        self.setup.reload()
        self.session.open(name)
        self.camera_label.setText(name)
        self.undistort.setChecked(True)
        self._show_session()
        self._start_worker()

    def _show_session(self):
        """Aligns the panel with a session just opened or reset."""
        self.intrinsics.clear()
        self.intrinsics.setToolTip("")
        if self.session.intrinsics:
            self.intrinsics.set_values(self.session.intrinsics)
            self.intrinsics.set_state(tr("Calibration saved in the rig"))
        self._rectify()
        self._update_ui()

    def _start_worker(self):
        if self.worker:
            return
        self.retry_btn.hide()
        self.video.clear_frame()
        self.message.emit(tr("Opening the camera…"))
        self.worker = CaptureWorker(partial(self.session.open_source, self.session.name),
                                    self.session.detect)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.ended.connect(self._on_ended)
        self._apply_board()
        self.worker.start()

    def _leave(self):
        self._stop_capture()
        name = self.session.name
        self.session.close()
        self._show_session()
        self.left.emit(name)

    def _discard_question(self) -> str:
        return tr("Leave without saving? The samples of “{name}” will be lost.") \
            .format(name=self.session.name)

    def _saved_message(self) -> str:
        return tr("Calibration of “{name}” saved in the rig").format(name=self.session.name)

    def _stop_capture(self):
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
        self.session.forget(self.session.name)
        self.video.clear_frame(message or tr("Camera closed"))
        self.message.emit(message or tr("Camera closed"))
        self.retry_btn.show()

    def _on_frame(self, image: np.ndarray, det):
        worker = self.worker
        if worker is None:  # image still queued after leaving the page
            return
        try:
            self._process(image, det)
        except Exception as exc:  # noqa: BLE001
            self.message.emit(tr("Error: {error}").format(error=exc))
        worker.ack()

    def _process(self, image: np.ndarray, det):
        name = self.session.name
        view = self.session.render(name, image, det)
        added, message = self.session.add(name, image, det, time.monotonic())
        if added:
            self._update_ui()
            self._calibrate()
        self.message.emit(message)
        self.video.show_bgr(view)

    # --------------------------------------------------------- Calibration
    def _calibration_started(self):
        self.intrinsics.set_state(tr("Calibrating…"))

    def _calibration_failed(self, message: str):
        self.intrinsics.set_state(tr("More varied views are needed to calibrate"))
        self.intrinsics.setToolTip(message)

    def _calibration_done(self, result: Intrinsics):
        self.intrinsics.set_values(result)
        self.intrinsics.set_state(tr("Calibration from the current samples"))
        self.intrinsics.setToolTip("")
        self._rectify()
        self._update_ui()

    def _rectify(self):
        """Applies the two controls of the preview."""
        self.session.alpha = self.alpha.value() / 100
        self.session.rectify(self.undistort.isChecked())
