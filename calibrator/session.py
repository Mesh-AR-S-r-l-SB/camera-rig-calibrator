"""What the two calibrations have in common: cameras, target, samples and jobs. No interface code."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Generic, TypeVar

import cv2
import numpy as np

from .storage.rig import Camera, RigStore
from .storage.settings import Settings
from .vision.board import Board, Detection
from .vision.intrinsics import SampleDB
from .vision.sources import CameraSource

Result = TypeVar("Result")  # what a calibration job returns


def configured_board(settings: Settings) -> Board:
    """The target in the settings; ValueError if it is not a possible one."""
    return Board(settings.pattern, settings.cols, settings.rows, settings.square_mm / 1000,
                 settings.marker_mm / 1000, settings.dictionary)


class Session(ABC, Generic[Result]):
    """What has been collected and computed for some cameras of the rig since they were opened."""

    def __init__(self, store: RigStore, settings: Settings):
        self.store = store
        self.settings = settings  # target and options, read when needed
        self.board: Board | None = None  # None if the settings describe an unusable one
        self.close()

    # ------------------------------------------------------------- Cameras
    def _start(self, cameras: dict[str, Camera]):
        """Starts on these cameras of the rig."""
        self.cameras = cameras
        self.reset()

    def close(self):
        """Leaves the cameras, dropping what is not saved."""
        self._start({})

    def reset(self):
        """Drops what has been collected."""
        self.samples = {name: SampleDB() for name in self.cameras}  # what each one has covered
        self.unsaved = False  # something collected is not saved to the rig yet
        self.job: Callable[[], Result] | None = None  # last asked for on what is collected
        self._stale = False   # something collected is not calibrated yet

    # -------------------------------------------------------------- Target
    def _make_board(self) -> Board:
        """The target in the settings; ValueError if this calibration cannot use it."""
        return configured_board(self.settings)

    def update_board(self) -> tuple[bool, str]:
        """Takes the target from the settings; a different one voids what has been collected.

        Returns whether it changed, and why the target cannot be used ("" if it can).
        """
        try:
            board, error = self._make_board(), ""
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

    # ------------------------------------------------------------- Samples
    @abstractmethod
    def add(self, name: str, image: np.ndarray, det: Detection | None,
            now: float) -> tuple[bool, str]:
        """Takes an image of a camera, read at `now` seconds, and keeps it if it is worth it.

        Returns whether it did, and what to tell the user.
        """

    @abstractmethod
    def forget(self, name: str):
        """Ignores what a camera last saw, once it is closed."""

    def render(self, name: str, image: np.ndarray, det: Detection | None) -> np.ndarray:
        """The image to show for a camera: covered areas in green, target found."""
        view = image.copy()
        self.samples[name].tint(view)
        if det is not None:
            det.draw(view)
        return view

    # --------------------------------------------------------- Calibration
    @property
    @abstractmethod
    def ready(self) -> bool:
        """True if there is a result good enough to be saved."""

    def invalidate(self):
        """Asks for a new calibration of the same data, after an option changed."""
        self._stale = True

    def next_job(self) -> Callable[[], Result] | None:
        """The calibration of what is collected, to run elsewhere; None if there is none to do."""
        if not self._stale:
            return None
        job = self._build_job()
        if job is not None:
            self._stale, self.job = False, job
        return job

    def accept(self, job: Callable[[], Result], result: Result) -> bool:
        """Takes what a job returned, unless it is not about what is collected anymore."""
        if job is not self.job:
            return False
        self._apply(result)
        return True

    @abstractmethod
    def _build_job(self) -> Callable[[], Result] | None:
        """The calibration of what is collected; None if it is not enough."""

    @abstractmethod
    def _apply(self, result: Result):
        """Keeps the result of the current job."""

    # -------------------------------------------------------------- Saving
    @abstractmethod
    def save_warning(self) -> tuple[str, str] | None:
        """Title and question to confirm before saving; None if nothing is lost."""

    @abstractmethod
    def save(self):
        """Writes the result in the rig."""
