"""Calibration session: sample collection and result, without the interface."""
from dataclasses import replace

import cv2
import numpy as np
import pytest

from calibrator.models import Intrinsics
from calibrator.session import CalibrationSession
from calibrator.storage.rig import Camera, RigStore
from calibrator.storage.settings import Settings
from calibrator.vision.board import Board, Detection

BOARD = Board()


@pytest.fixture
def session(tmp_path) -> CalibrationSession:
    """A session on the camera "cam" of a new rig."""
    store = RigStore(tmp_path / "cameras.yaml")
    store.put("cam", Camera())
    session = CalibrationSession(store, Settings(path=tmp_path / "calibrator.yaml"))
    session.open("cam")
    return session


IMAGE = np.zeros((480, 640, 3), np.uint8)


def view(offset: float) -> Detection:
    """The target seen face on, shifted by `offset` pixels."""
    corners = BOARD.object_points()[:, :2] / BOARD.square * 40 + 50 + offset
    return Detection(BOARD, corners.reshape(-1, 1, 2).astype(np.float32), np.arange(len(corners)))


def intrinsics() -> Intrinsics:
    K = np.array([[500.0, 0, 320], [0, 500, 240], [0, 0, 1]])
    return Intrinsics("plumb_bob", (640, 480), K, np.array([-0.3, 0, 0, 0, 0]), 0.2, views=3)


def test_views_are_kept_only_when_still_and_new(session):
    """A view is kept only if the target holds still and the pose is not already there."""
    assert session.update_board() == (True, "")
    assert session.board == BOARD
    assert not session.add(IMAGE, None)[0]
    assert not session.add(IMAGE, view(0))[0]  # nothing to compare with yet
    assert session.add(IMAGE, view(0))[0]
    assert not session.add(IMAGE, view(1))[0]  # same pose
    assert not session.add(IMAGE, view(100))[0]  # moving
    assert len(session.db) == 1 and session.unsaved and session.db.coverage.any()


def test_changed_target_voids_samples(session):
    """A different target drops the samples, and what was found of the previous one is ignored."""
    session.update_board()
    session.settings.max_speed_px = 0
    assert session.add(IMAGE, view(0))[0]
    session.settings.cols = 8
    assert session.update_board() == (True, "") and not len(session.db) and not session.unsaved
    assert not session.add(IMAGE, view(0))[0]
    session.settings.square_mm = 0
    changed, error = session.update_board()
    assert changed and error and session.board is None and session.detect(IMAGE) is None
    with pytest.raises(ValueError):
        session.target_svg()


def test_result_for_dropped_samples_is_discarded(session):
    """A calibration that finishes after the samples were reset is not taken."""
    session.update_board()
    session.settings.max_speed_px, session.settings.accept_all = 0, True

    def job():
        for _ in range(3):
            session.add(IMAGE, view(0))
        return session.next_job()

    old = job()
    assert session.next_job() is None  # nothing new
    session.reset()
    assert not session.accept(old, intrinsics()) and session.calib is None
    assert session.accept(job(), intrinsics()) and session.calib.views == 3


def test_saved_calibration_is_restored_on_reset(session):
    """A session starts from the calibration in the rig, unless the source has changed since."""
    assert not session.replaces_calibration
    session.calib = intrinsics()
    session.save(0.0)
    assert session.replaces_calibration and not session.unsaved
    session.close()
    assert session.calib is None and session.name == ""
    session.open("cam")
    assert session.from_file and session.calib.rms == 0.2 and not session.ready
    assert not session.calib.views  # how it went is not stored
    session.calib = None
    session.reset()
    assert session.from_file
    session.store.put("cam", replace(session.store.cameras["cam"], source="1"))
    session.open("cam")
    assert session.calib is None


def test_preview_shows_target_and_coverage(session):
    """The preview marks the target and the covered areas without touching the image, and is rectified only on request."""
    session.update_board()
    session.settings.max_speed_px = 0
    assert session.render(IMAGE, view(0)).any() and not session.render(IMAGE, None).any()
    session.add(IMAGE, view(0))
    plain = session.render(IMAGE, None)
    assert plain.any() and not IMAGE.any()
    session.calib = intrinsics()
    session.rectify(0.0)
    assert not np.array_equal(session.render(IMAGE, None), plain)
    session.rectify(None)
    assert np.array_equal(session.render(IMAGE, None), plain)


def test_detection_follows_the_current_target(session):
    """The target drawn from the settings is found in an image, until another one is chosen."""
    session.update_board()
    image = np.full((400, 550), 255, np.uint8)
    image[50:400, 25:525] = np.kron(1 - np.indices((7, 10)).sum(axis=0) % 2, np.ones((50, 50))) * 255
    image = cv2.cvtColor(cv2.copyMakeBorder(image, 0, 50, 0, 0, cv2.BORDER_CONSTANT, value=255),
                         cv2.COLOR_GRAY2BGR)
    det = session.detect(image)
    assert det.board == BOARD and len(det.ids) == 54
    session.settings.cols = 12
    session.update_board()
    assert session.detect(image) is None
