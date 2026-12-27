"""Calibration session: sample collection and result, without the interface."""
from dataclasses import replace

import numpy as np

from calibrator.session import CalibrationSession
from calibrator.storage.models import Intrinsics
from calibrator.storage.rig import Camera
from calibrator.vision.board import Board, Detection
from calibrator.vision.calibration import CalibrationResult

BOARD = Board()


def view(offset: float) -> Detection:
    """The target seen face on, shifted by `offset` pixels."""
    corners = BOARD.object_points()[:, :2] / BOARD.square * 40 + 50 + offset
    return Detection(corners.reshape(-1, 1, 2).astype(np.float32), np.arange(len(corners)))


def intrinsics() -> Intrinsics:
    return Intrinsics("plumb_bob", (640, 480), np.eye(3) * 500, np.zeros(5), 0.2)


def result() -> CalibrationResult:
    return CalibrationResult(intrinsics(), [0, 1, 2], [])


def test_views_are_kept_only_when_still_and_new():
    """A view is kept only if the target holds still and the pose is not already there."""
    session = CalibrationSession()
    assert session.update_board() == (True, "")
    assert session.board == BOARD
    frame = np.zeros((480, 640, 3), np.uint8)
    assert not session.add(frame, None)[0]
    assert not session.add(frame, view(0))[0]  # nothing to compare with yet
    assert session.add(frame, view(0))[0]
    assert not session.add(frame, view(1))[0]  # same pose
    assert not session.add(frame, view(100))[0]  # moving
    assert len(session.db) == 1 and session.unsaved and session.coverage.any()


def test_result_for_dropped_samples_is_discarded():
    """A calibration that finishes after the samples were reset is not taken."""
    session = CalibrationSession()
    token = session.token
    session.reset()
    assert not session.accept(token, result()) and session.calib is None
    assert session.accept(session.token, result()) and session.calib is not None


def test_saved_calibration_is_restored_on_reset():
    """A session starts from the calibration in the rig, unless the source has changed since."""
    camera = Camera().with_intrinsics(intrinsics(), intrinsics().K)
    session = CalibrationSession("cam", camera)
    assert session.from_file and session.calib.rms == 0.2 and not session.ready
    session.accept(session.token, result())
    session.reset()
    assert session.from_file
    changed = replace(camera, source="1", calibrated_source="0")
    assert CalibrationSession("cam", changed).calib is None
