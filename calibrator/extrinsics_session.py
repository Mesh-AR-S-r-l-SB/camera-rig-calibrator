"""Extrinsic calibration of the rig: shared views, poses and saving. No interface code."""
from __future__ import annotations

from collections.abc import Callable
from functools import partial

import cv2
import numpy as np

from .i18n import tr
from .models import Extrinsics
from .session import configured_board
from .storage.rig import Camera, RigStore
from .storage.settings import Settings
from .vision.board import Board, Detection
from .vision.extrinsics import MIN_SHARED, calibrate_rig, linked_cameras
from .vision.intrinsics import SampleDB
from .vision.sources import CameraSource

TARGET_VIEWS = 10  # shared views wanted for every camera
HOLD_TIME = 1.0    # seconds the target must be still: the cameras are not synchronised
MAX_AGE = 1.0      # seconds after which the last image of a camera is too old to be used


class ExtrinsicsSession:
    """What has been collected and computed for the rig since its calibration was opened."""

    def __init__(self, store: RigStore, settings: Settings):
        self.store = store
        self.settings = settings  # target and options, read when needed
        self.board: Board | None = None  # None if the settings describe an unusable one
        self.close()

    # ----------------------------------------------------------------- Rig
    def open(self):
        """Starts on the cameras of the rig that have valid intrinsics."""
        self.cameras: dict[str, Camera] = {
            name: c for name, c in self.store.cameras.items() if c.has_valid_intrinsics}
        self.reference = next(iter(self.cameras), "")
        self.reset()

    def close(self):
        """Leaves the rig, dropping what is not saved."""
        self.cameras = {}
        self.reference = ""
        self.reset()

    def reset(self):
        """Drops the views and the poses."""
        self.views: list[dict[str, Detection]] = []  # by camera, at the same moment
        self.samples = {name: SampleDB() for name in self.cameras}  # what each one has covered
        self.poses: dict[str, Extrinsics] = {}
        self.unsaved = False  # views not yet saved to the rig
        self.job: Callable[[], dict[str, Extrinsics]] | None = None  # last asked for on these views
        self._stale = False   # some views are not calibrated yet
        self._seen: dict[str, tuple[Detection, float]] = {}   # last detection, and when
        self._still: dict[str, tuple[Detection, float]] = {}  # where it stopped, and when

    @property
    def missing(self) -> list[str]:
        """The cameras of the rig that would be saved without a pose."""
        return [name for name in self.store.cameras if name not in self.poses]

    def save(self):
        """Writes the poses in the rig; the cameras left out lose the one they had."""
        self.store.put_extrinsics(self.poses)
        self.unsaved = False

    # -------------------------------------------------------------- Target
    def update_board(self) -> tuple[bool, str]:
        """Takes the target from the settings; a different one voids the collected views.

        Returns whether it changed, and why the target cannot be used ("" if it can).
        """
        try:
            board, error = configured_board(self.settings), ""
            if not board.has_orientation:
                board, error = None, tr(
                    "it looks the same upside down. Use a ChArUco, or a chessboard "
                    "with an even number of corners on one side and an odd one on the other")
        except Exception as exc:  # noqa: BLE001 - shown to the user
            board, error = None, str(exc)
        if board == self.board:
            return False, error
        self.board = board
        self.reset()
        return True, error

    def target_svg(self) -> str:
        """The target in the settings, to be printed; ValueError if it is not a possible one."""
        return configured_board(self.settings).svg()

    # -------------------------------------------- Capture (from other threads)
    def open_source(self, name: str) -> CameraSource:
        """Opens a camera; OSError if it cannot."""
        camera = self.cameras[name]
        return CameraSource(camera.source, *camera.resolution)

    def detect(self, image: np.ndarray) -> Detection | None:
        """Looks for the current target in an image."""
        board = self.board  # may be replaced meanwhile
        return board.detect(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)) if board else None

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
        if len(view) < 2:
            return False, tr("Target seen only by “{name}”: show it to at least two cameras") \
                .format(name=next(iter(view)))
        if self.settings.max_speed_px > 0 and any(now - self._still[n][1] < HOLD_TIME
                                                  for n in view):
            return False, tr("Target detected by {count} cameras - hold still").format(
                count=len(view))
        # Worth it if the pose is new for at least one camera
        new = [self.samples[n].add(d, self.cameras[n].intrinsics.image_size,
                                   filter_similar=not self.settings.accept_all)
               for n, d in view.items()]
        if not any(new):
            return False, tr("Target detected - pose already captured, move or tilt it")
        self.views.append(view)
        for n, d in view.items():
            self._still[n] = d, now  # left there, it is not taken again at every image
        self.unsaved = self._stale = True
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
        """How many of the collected views include a camera."""
        return sum(name in view for view in self.views)

    def render(self, name: str, image: np.ndarray, det: Detection | None) -> np.ndarray:
        """The image to show for a camera: covered areas in green, target found."""
        view = image.copy()
        self.samples[name].tint(view)
        if det is not None:
            det.draw(view)
        return view

    # --------------------------------------------------------- Calibration
    @property
    def ready(self) -> bool:
        """True if there are poses, and enough views for each."""
        return bool(self.poses) and all(self.view_count(n) >= TARGET_VIEWS for n in self.poses)

    def set_reference(self, name: str):
        """Chooses the camera the poses refer to; the ones with another reference are void."""
        if name != self.reference:
            self.reference, self.poses, self.job = name, {}, None
            self.invalidate()

    def invalidate(self):
        """Asks for a new calibration of the same views, after an option changed."""
        self._stale = bool(self.views)

    def next_job(self) -> Callable[[], dict[str, Extrinsics]] | None:
        """The calibration of the current views, to run elsewhere; None if nothing is new."""
        if not self._stale or len(self.views) < MIN_SHARED \
                or len(linked_cameras(self.views, self.reference)) < 2:
            return None
        self._stale = False
        self.job = partial(calibrate_rig, {n: c.intrinsics for n, c in self.cameras.items()},
                           list(self.views), self.reference, self.settings.reject_outliers)
        return self.job

    def accept(self, job: Callable, poses: dict[str, Extrinsics]) -> bool:
        """Takes what a job returned, unless its views are gone or the reference changed."""
        if job is not self.job:
            return False
        self.poses = poses
        return True


def _movement(a: Detection, b: Detection) -> float:
    """Mean distance, in pixels, between the points found in both detections."""
    _, in_a, in_b = np.intersect1d(a.ids, b.ids, return_indices=True)
    if not len(in_a):
        return float("inf")
    distances = a.corners.reshape(-1, 2)[in_a] - b.corners.reshape(-1, 2)[in_b]
    return float(np.linalg.norm(distances, axis=1).mean())
