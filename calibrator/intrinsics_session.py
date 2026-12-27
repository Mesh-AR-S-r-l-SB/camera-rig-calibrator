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
from .session import Session
from .storage.rig import Camera, RigStore
from .storage.settings import Settings
from .vision.board import Detection
from .vision.intrinsics import SampleDB, calibrate


class IntrinsicsSession(Session[Intrinsics]):
    """What has been collected and computed for a camera since its calibration was opened."""

    def __init__(self, store: RigStore, settings: Settings):
        self.alpha = 0.0  # scale of the rectified image, in the preview and in the saved file
        super().__init__(store, settings)

    # -------------------------------------------------------------- Camera
    def open(self, name: str):
        """Starts on a camera of the rig, from its saved calibration."""
        self._start({name: self.store.cameras[name]})

    @property
    def name(self) -> str:
        """The camera being calibrated, "" if none."""
        return next(iter(self.cameras), "")

    @property
    def camera(self) -> Camera:
        """The setup of the camera when it was opened."""
        return next(iter(self.cameras.values()), Camera())

    @property
    def db(self) -> SampleDB:
        """The views of the camera; empty if none is open."""
        return self.samples.get(self.name, SampleDB())

    def reset(self):
        """Drops the samples and goes back to the saved calibration, if any."""
        super().reset()
        # a calibration made on another source is not the one of this camera
        self.intrinsics: Intrinsics | None = (None if self.camera.source_changed
                                         else self.camera.intrinsics)
        self.from_file = self.intrinsics is not None  # not from the samples of this session
        self._previous_corners: np.ndarray | None = None
        self._maps: tuple[np.ndarray, np.ndarray] | None = None  # to rectify what is shown

    # -------------------------------------------------------------- Saving
    def save_warning(self) -> tuple[str, str] | None:
        """Asks before overwriting a calibration, or data that cannot be read."""
        saved = self.store.cameras.get(self.name, Camera())
        if not saved.is_calibrated and saved.error is None:
            return None
        return (tr("Camera already calibrated"),
                tr("Replace the calibration of “{name}”?").format(name=self.name))

    def save(self):
        """Writes the calibration in the rig."""
        camera = self.store.cameras.get(self.name, Camera())
        camera = camera.with_setup(self.camera.source, self.intrinsics.image_size)
        self.store.put(self.name, camera.with_intrinsics(self.intrinsics, self.alpha))
        self.unsaved = False

    # ------------------------------------------------------------- Samples
    @property
    def ready(self) -> bool:
        """True if the calibration comes from samples that cover all the parameters."""
        return (self.intrinsics is not None and not self.from_file
                and all(v >= 1.0 for v in self.db.progress().values()))

    def add(self, name: str, image: np.ndarray, det: Detection | None,
            now: float) -> tuple[bool, str]:
        """Keeps the view if it is worth it; returns whether it did, and what to tell the user.

        Movement is measured from the previous image, so `now` does not matter.
        """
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

    def forget(self, name: str):
        """Ignores what the camera last saw, once it is closed."""
        self._previous_corners = None

    # ------------------------------------------------------------- Preview
    def rectify(self, on: bool):
        """Rectifies the preview with the current calibration, if any, or stops doing it."""
        self._maps = None
        if self.intrinsics and on:
            try:
                self._maps = self.intrinsics.rectify_maps(self.alpha)
            except cv2.error:
                pass  # calibration still too rough: preview left unrectified

    def render(self, name: str, image: np.ndarray, det: Detection | None) -> np.ndarray:
        """The image to show: covered areas in green, target found, distortion removed."""
        view = super().render(name, image, det)
        if self._maps and image.shape[1::-1] == self.intrinsics.image_size:
            view = cv2.remap(view, *self._maps, cv2.INTER_LINEAR)
        return view

    # --------------------------------------------------------- Calibration
    def _build_job(self) -> Callable[[], Intrinsics] | None:
        if len(self.db) < 3:
            return None
        return partial(calibrate, list(self.db.detections), self.db.image_size,
                       self.settings.model, self.settings.reject_outliers)

    def _apply(self, result: Intrinsics):
        self.intrinsics, self.from_file = result, False
