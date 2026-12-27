"""State of the calibration of one camera: samples, coverage and result. No interface code."""
from __future__ import annotations

from collections.abc import Callable
from functools import partial

import cv2
import numpy as np

from .i18n import tr
from .storage.models import Intrinsics
from .storage.rig import Camera
from .storage.settings import Settings
from .vision.board import Board, Detection
from .vision.calibration import CalibrationResult, calibrate, new_camera_matrix
from .vision.samples import SampleDB


class CalibrationSession:
    """What has been collected and computed for a camera since its calibration was opened."""

    def __init__(self, name: str = "", camera: Camera | None = None,
                 settings: Settings | None = None):
        self.settings = settings or Settings()  # target and options, read when needed
        self.name = name
        self.camera = camera or Camera()
        self.db = SampleDB()
        self.board: Board | None = None
        self.reset()

    def reset(self):
        """Drops the samples and goes back to the saved calibration, if any."""
        self.db.clear()
        # a calibration made on another source is not the one of this camera
        self.calib: Intrinsics | None = (None if self.camera.source_changed
                                         else self.camera.intrinsics)
        self.from_file = self.calib is not None  # not from the samples of this session
        self.coverage: np.ndarray | None = None
        self.unsaved = False                     # samples not yet saved to the rig
        self._stale = False                      # some samples are not calibrated yet
        self._previous_corners: np.ndarray | None = None
        self.token = object()                    # results asked for before a reset are discarded

    def update_board(self) -> tuple[bool, str]:
        """Takes the target from the settings; a different one voids the collected samples.

        Returns whether it changed, and why the target is invalid ("" if it is not).
        """
        try:
            board, error = Board.from_settings(self.settings), ""
        except Exception as exc:  # noqa: BLE001 - shown to the user
            board, error = None, str(exc)
        if board == self.board:
            return False, error
        self.board = board
        self.reset()
        return True, error

    @property
    def ready(self) -> bool:
        """True if the calibration comes from samples that cover all the parameters."""
        return (self.calib is not None and not self.from_file
                and all(v >= 1.0 for v in self.db.progress()))

    def coverage_for(self, shape: tuple[int, int]) -> np.ndarray:
        """Mask of the areas of the frame where samples have been taken."""
        if self.coverage is None or self.coverage.shape != shape:
            self.coverage = np.zeros(shape, np.uint8)
        return self.coverage

    def add(self, frame: np.ndarray, det: Detection | None) -> tuple[bool, str]:
        """Keeps the view if it is worth it; returns whether it did, and what to tell the user."""
        if det is None:
            self._previous_corners = None
            return False, tr("Target not detected") if self.board else tr("Invalid target")
        points = det.corners.reshape(-1, 2)
        previous, self._previous_corners = self._previous_corners, points
        max_speed = self.settings.max_speed_px  # from the previous frame, 0 = any
        if max_speed > 0 and (
                previous is None or previous.shape != points.shape
                or np.linalg.norm(points - previous, axis=1).mean() > max_speed):
            return False, tr("Target detected - hold still")
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if not self.db.add(self.board, det, gray, filter_similar=not self.settings.accept_all):
            return False, tr("Target detected - pose already captured, move or tilt it")
        cv2.fillConvexPoly(self.coverage_for(gray.shape), cv2.convexHull(points.astype(np.int32)),
                           255)
        self.unsaved = self._stale = True
        return True, tr("Sample {count} captured").format(count=len(self.db))

    def invalidate(self):
        """Asks for a new calibration of the same samples, after an option changed."""
        self._stale = bool(self.db.samples)

    def next_job(self) -> Callable[[], CalibrationResult] | None:
        """The calibration of the current samples, to run elsewhere; None if nothing is new."""
        if not self._stale or len(self.db) < 3:
            return None
        self._stale = False
        return partial(calibrate, self.board, list(self.db.samples), self.db.image_size,
                       self.settings.model, self.settings.reject_outliers)

    def accept(self, token: object, result: CalibrationResult) -> bool:
        """Takes a result, unless it refers to samples that are gone."""
        if token is not self.token:
            return False
        self.calib, self.from_file = result.intrinsics, False
        return True

    def calibrated_camera(self, previous: Camera, alpha: float) -> Camera:
        """The camera to store: `previous` in the rig file, with this calibration and source."""
        camera = previous.with_setup(self.camera.source, self.calib.image_size)
        return camera.with_intrinsics(self.calib, new_camera_matrix(self.calib, alpha))
