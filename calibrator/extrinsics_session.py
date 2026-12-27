"""Extrinsic calibration of the rig: shared views, poses and saving. No interface code."""
from __future__ import annotations

from collections.abc import Callable
from functools import partial

import cv2
import numpy as np

from .i18n import tr
from .models import Extrinsics
from .session import Session
from .vision.board import Board, Detection
from .vision.extrinsics import MIN_SHARED, calibrate_rig, linked_cameras

TARGET_VIEWS = 10  # shared views wanted for every camera
HOLD_TIME = 1.0    # seconds the target must be still: the cameras are not synchronised
MAX_AGE = 1.0      # seconds after which the last image of a camera is too old to be used


class ExtrinsicsSession(Session[dict[str, Extrinsics]]):
    """What has been collected and computed for the rig since its calibration was opened."""

    # ----------------------------------------------------------------- Rig
    def open(self):
        """Starts on the cameras of the rig that have valid intrinsics."""
        self._start({name: c for name, c in self.store.cameras.items() if c.has_valid_intrinsics})

    def reset(self):
        """Drops the views, the origin and the poses."""
        super().reset()
        self.views: list[dict[str, Detection]] = []  # by camera, at the same moment
        self.poses: dict[str, Extrinsics] = {}
        self.origin: int | None = None  # view that gives the world frame
        self.setting_origin = False     # the next still target gives it
        self._seen: dict[str, tuple[Detection, float]] = {}   # last detection, and when
        self._still: dict[str, tuple[Detection, float]] = {}  # where it stopped, and when

    # -------------------------------------------------------------- Saving
    @property
    def missing(self) -> list[str]:
        """The cameras of the rig that would be saved without a pose."""
        return [name for name in self.store.cameras if name not in self.poses]

    def save_warning(self) -> tuple[str, str] | None:
        """Asks before leaving cameras without extrinsics."""
        if not self.missing:
            return None
        return (tr("Cameras without a pose"),
                tr("These cameras will have no extrinsics: {names}. Save anyway?")
                .format(names=", ".join(self.missing)))

    def save(self):
        """Writes the poses in the rig; the cameras left out lose the one they had."""
        self.store.put_extrinsics(self.poses)
        self.unsaved = False

    # -------------------------------------------------------------- Target
    def _make_board(self) -> Board:
        board = super()._make_board()
        if not board.has_orientation:
            raise ValueError(tr(
                "it looks the same upside down. Use a ChArUco, or a chessboard "
                "with an even number of corners on one side and an odd one on the other"))
        return board

    # --------------------------------------------------------------- Views
    def add(self, name: str, image: np.ndarray, det: Detection | None,
            now: float) -> tuple[bool, str]:
        """Takes an image of a camera, read at `now` seconds, and keeps a view if it is worth it.

        Returns whether it did, and what to tell the user.
        """
        size, expected = image.shape[1::-1], self.cameras[name].intrinsics.image_size
        if size != expected:
            self.forget(name)
            raise ValueError(
                tr("“{name}” gives {new} images but was calibrated at {old}").format(
                    name=name, new="{}×{}".format(*size), old="{}×{}".format(*expected)))
        self._look(name, det, now)
        view = {n: d for n, (d, time) in self._seen.items() if now - time <= MAX_AGE}
        if self.board is None:
            return False, tr("Invalid target")
        if not view:
            return False, tr("Target not detected")
        if len(view) < 2 and not self.setting_origin:
            return False, tr("Target seen only by “{name}”: show it to at least two cameras") \
                .format(name=next(iter(view)))
        if self.settings.max_speed_px > 0 and any(now - self._still[n][1] < HOLD_TIME
                                                  for n in view):
            if self.setting_origin:
                return False, tr("Hold the target still to set the origin")
            return False, tr("Target detected by {count} cameras - hold still").format(
                count=len(view))
        # Worth it if the pose is new for at least one camera
        new = [self.samples[n].add(d, self.cameras[n].intrinsics.image_size,
                                   filter_similar=not (self.settings.accept_all
                                                       or self.setting_origin))
               for n, d in view.items()]
        if not any(new) and not self.setting_origin:
            return False, tr("Target detected - pose already captured, move or tilt it")
        self.views.append(view)
        for n, d in view.items():
            self._still[n] = d, now  # left there, it is not taken again at every image
        self.unsaved = self._stale = True
        if self.setting_origin:  # the poses found so far are in another frame
            self.origin, self.setting_origin = len(self.views) - 1, False
            self.poses, self.job = {}, None
            return True, tr("Origin set, seen by {cameras}").format(cameras=", ".join(view))
        return True, tr("View {count} captured by {cameras} cameras").format(
            count=len(self.views), cameras=len(view))

    def forget(self, name: str):
        """Ignores what a camera last saw, once it is closed."""
        self._seen.pop(name, None)

    def _look(self, name: str, det: Detection | None, now: float):
        """Updates where a camera sees the target, and since when it is still."""
        last = self._seen.pop(name, None)
        if det is None or det.board != self.board:  # or found before the target was changed
            return
        self._seen[name] = det, now
        # Compared with where it stopped, not with the last image: slow movements count too
        if last is None or now - last[1] > MAX_AGE or \
                _movement(self._still[name][0], det) > self.settings.max_speed_px:
            self._still[name] = det, now

    def view_count(self, name: str) -> int:
        """How many of the views a camera shares with others include it."""
        return sum(name in view and len(view) > 1 for view in self.views)

    # --------------------------------------------------------- Calibration
    @property
    def ready(self) -> bool:
        """True if there are poses in the world frame, and enough views for each."""
        return self.origin is not None and bool(self.poses) and all(self.view_count(n) >= TARGET_VIEWS for n in self.poses)

    @property
    def reference(self) -> str:
        """The camera the others are linked to: the best linked of the ones that see the origin."""
        names = self.cameras if self.origin is None else self.views[self.origin]
        return max(names, key=lambda n: len(linked_cameras(self.views, n)), default="")

    def _build_job(self) -> Callable[[], dict[str, Extrinsics]] | None:
        if len(self.views) < MIN_SHARED or len(linked_cameras(self.views, self.reference)) < 2:
            return None
        return partial(calibrate_rig, {n: c.intrinsics for n, c in self.cameras.items()},
                       list(self.views), self.reference, self.settings.reject_outliers,
                       self.origin)

    def _apply(self, result: dict[str, Extrinsics]):
        self.poses = result


def _movement(a: Detection, b: Detection) -> float:
    """Mean distance, in pixels, between the points found in both detections."""
    _, in_a, in_b = np.intersect1d(a.ids, b.ids, return_indices=True)
    if not len(in_a):
        return float("inf")
    distances = a.corners.reshape(-1, 2)[in_a] - b.corners.reshape(-1, 2)[in_b]
    return float(np.linalg.norm(distances, axis=1).mean())
