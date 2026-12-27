"""Calibration of one camera of the rig, from the first image to saving. No interface code.

The interface works only with this: computer vision is behind it.
"""
from __future__ import annotations

from collections.abc import Callable
from functools import partial

import cv2
import numpy as np

from .i18n import tr
from .models import Intrinsics
from .storage.rig import Camera, RigStore
from .storage.settings import Settings
from .vision.board import Board, Detection
from .vision.intrinsics import SampleDB, calibrate
from .vision.sources import CameraSource


class CalibrationSession:
    """What has been collected and computed for a camera since its calibration was opened."""

    def __init__(self, store: RigStore, settings: Settings):
        self.store = store
        self.settings = settings  # target and options, read when needed
        self.db = SampleDB()
        self.board: Board | None = None  # None if the settings describe an impossible one
        self.close()

    # -------------------------------------------------------------- Camera
    def open(self, name: str):
        """Starts on a camera of the rig, from its saved calibration."""
        self.name = name
        self.camera = self.store.cameras[name]
        self.reset()

    def close(self):
        """Leaves the camera, dropping what is not saved."""
        self.name = ""
        self.camera = Camera()
        self.reset()

    def reset(self):
        """Drops the samples and goes back to the saved calibration, if any."""
        self.db.clear()
        # a calibration made on another source is not the one of this camera
        self.calib: Intrinsics | None = (None if self.camera.source_changed
                                         else self.camera.intrinsics)
        self.from_file = self.calib is not None  # not from the samples of this session
        self.unsaved = False                     # samples not yet saved to the rig
        self.job: Callable[[], Intrinsics] | None = None  # last asked for on these samples
        self._stale = False                      # some samples are not calibrated yet
        self._previous_corners: np.ndarray | None = None
        self._maps: tuple[np.ndarray, np.ndarray] | None = None  # to rectify what is shown

    @property
    def replaces_calibration(self) -> bool:
        """True if saving overwrites a calibration, or data that cannot be read."""
        saved = self.store.cameras.get(self.name, Camera())
        return saved.is_calibrated or saved.error is not None

    def save(self, alpha: float):
        """Writes the calibration in the rig; `alpha` is the scale of the rectified image."""
        camera = self.store.cameras.get(self.name, Camera())
        camera = camera.with_setup(self.camera.source, self.calib.image_size)
        self.store.put(self.name, camera.with_intrinsics(self.calib, alpha))
        self.unsaved = False

    # -------------------------------------------------------------- Target
    def update_board(self) -> tuple[bool, str]:
        """Takes the target from the settings; a different one voids the collected samples.

        Returns whether it changed, and why the target is invalid ("" if it is not).
        """
        try:
            board, error = self._configured_board(), ""
        except Exception as exc:  # noqa: BLE001 - shown to the user
            board, error = None, str(exc)
        if board == self.board:
            return False, error
        self.board = board
        self.reset()
        return True, error

    def target_svg(self) -> str:
        """The target in the settings, to be printed; ValueError if it is not a possible one."""
        return self._configured_board().svg()

    def _configured_board(self) -> Board:
        s = self.settings
        return Board(s.pattern, s.cols, s.rows, s.square_mm / 1000, s.marker_mm / 1000,
                     s.dictionary)

    # ------------------------------------- Capture (also from another thread)
    def open_source(self) -> CameraSource:
        """Opens the camera; OSError if it cannot."""
        return CameraSource(self.camera.source, *self.camera.resolution)

    def detect(self, image: np.ndarray) -> Detection | None:
        """Looks for the current target in an image of the camera."""
        board = self.board  # may be replaced meanwhile
        return board.detect(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)) if board else None

    # ------------------------------------------------------------- Samples
    @property
    def ready(self) -> bool:
        """True if the calibration comes from samples that cover all the parameters."""
        return (self.calib is not None and not self.from_file
                and all(v >= 1.0 for v in self.db.progress().values()))

    def add(self, image: np.ndarray, det: Detection | None) -> tuple[bool, str]:
        """Keeps the view if it is worth it; returns whether it did, and what to tell the user."""
        if det is None or det.board != self.board:  # or found before the target was changed
            self._previous_corners = None
            return False, tr("Target not detected") if self.board else tr("Invalid target")
        points = det.corners.reshape(-1, 2)
        previous, self._previous_corners = self._previous_corners, points
        max_speed = self.settings.max_speed_px  # from the previous image, 0 = any
        if max_speed > 0 and (
                previous is None or previous.shape != points.shape
                or np.linalg.norm(points - previous, axis=1).mean() > max_speed):
            return False, tr("Target detected - hold still")
        size = image.shape[1], image.shape[0]
        if not self.db.add(det, size, filter_similar=not self.settings.accept_all):
            return False, tr("Target detected - pose already captured, move or tilt it")
        self.unsaved = self._stale = True
        return True, tr("Sample {count} captured").format(count=len(self.db))

    # ------------------------------------------------------------- Preview
    def rectify(self, alpha: float | None):
        """Rectifies the preview with the current calibration, if any; None turns it off."""
        self._maps = None
        if self.calib and alpha is not None:
            try:
                self._maps = self.calib.rectify_maps(alpha)
            except cv2.error:
                pass  # calibration still too rough: preview left unrectified

    def render(self, image: np.ndarray, det: Detection | None) -> np.ndarray:
        """The image to show: covered areas in green, target found, distortion removed."""
        view = image.copy()
        size = image.shape[1], image.shape[0]
        if size == self.db.image_size:
            covered = self.db.coverage > 0
            view[covered] = (0.75 * view[covered] + 0.25 * np.array((0, 200, 0))).astype(np.uint8)
        if det is not None:
            det.draw(view)
        if self._maps and size == self.calib.image_size:
            view = cv2.remap(view, *self._maps, cv2.INTER_LINEAR)
        return view

    # --------------------------------------------------------- Calibration
    def invalidate(self):
        """Asks for a new calibration of the same samples, after an option changed."""
        self._stale = len(self.db) > 0

    def next_job(self) -> Callable[[], Intrinsics] | None:
        """The calibration of the current samples, to run elsewhere; None if nothing is new."""
        if not self._stale or len(self.db) < 3:
            return None
        self._stale = False
        self.job = partial(calibrate, list(self.db.detections), self.db.image_size,
                           self.settings.model, self.settings.reject_outliers)
        return self.job

    def accept(self, job: Callable[[], Intrinsics], calib: Intrinsics) -> bool:
        """Takes what a job returned, unless its samples are gone."""
        if job is not self.job:
            return False
        self.calib, self.from_file = calib, False
        return True
