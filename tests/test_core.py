"""Calibration: target detection, samples, solving and saving.

Synthetic data: the target is projected with a known camera, which calibration must recover.
"""
import cv2
import numpy as np
import pytest

from calibrator.vision.board import Board, Detection
from calibrator.vision.intrinsics import SampleDB, calibrate, linear_error

SIZE = (1280, 960)
K_TRUE = np.array([[900.0, 0, 640], [0, 900, 480], [0, 0, 1]])
D_PINHOLE = np.array([-0.25, 0.08, 0.001, -0.001, 0.0])
D_FISH = np.array([0.05, -0.02, 0.01, -0.005])


def make_views(board, fisheye, n=30, seed=0):
    rng = np.random.default_rng(seed)
    obj = board.object_points()
    w = (board.cols - 1) * board.square
    h = (board.rows - 1) * board.square
    center = np.array([w / 2, h / 2, 0.0])
    views = []
    while len(views) < n:
        rvec = rng.uniform(-0.5, 0.5, 3)
        R = cv2.Rodrigues(rvec)[0]
        t = np.array([rng.uniform(-0.15, 0.15), rng.uniform(-0.1, 0.1),
                      rng.uniform(0.5, 1.0)]) - R @ center
        if fisheye:
            pts, _ = cv2.fisheye.projectPoints(obj.reshape(1, -1, 3).astype(np.float64),
                                               cv2.Rodrigues(R)[0], t, K_TRUE, D_FISH)
        else:
            pts, _ = cv2.projectPoints(obj, cv2.Rodrigues(R)[0], t, K_TRUE, D_PINHOLE)
        pts = pts.reshape(-1, 1, 2).astype(np.float32)
        pts += rng.normal(0, 0.1, pts.shape).astype(np.float32)
        if (pts[:, 0, 0] < 0).any() or (pts[:, 0, 0] >= SIZE[0]).any() \
                or (pts[:, 0, 1] < 0).any() or (pts[:, 0, 1] >= SIZE[1]).any():
            continue
        views.append(Detection(board, pts, np.arange(len(obj))))
    return views


@pytest.mark.parametrize("model,fisheye,dist", [
    ("plumb_bob", False, D_PINHOLE), ("rational_polynomial", False, D_PINHOLE),
    ("equidistant", True, D_FISH)])
def test_calibration_recovers_intrinsics(model, fisheye, dist):
    """From simulated views of a known camera, calibration recovers focal length and optical centre (within 5 px) with RMS below 0.5 px. Repeated for the three distortion models."""
    board = Board("chessboard", 9, 6, 0.03)
    views = make_views(board, fisheye)
    intrinsics = calibrate(views, SIZE, model)
    assert intrinsics.rms < 0.5
    assert abs(intrinsics.K[0, 0] - 900) < 5 and abs(intrinsics.K[1, 1] - 900) < 5
    assert abs(intrinsics.K[0, 2] - 640) < 5 and abs(intrinsics.K[1, 2] - 480) < 5
    err = linear_error(views[0], intrinsics)
    assert err is not None and err < 0.5


def test_sample_db_diversity_and_progress():
    """Sample collection drops duplicate poses (when the filter is on), keeps progress between 0 and 1 and rejects images of a different resolution."""
    board = Board("chessboard", 9, 6, 0.03)
    views = make_views(board, False, n=60)
    db = SampleDB()
    assert db.add(views[0], SIZE)
    assert not db.add(views[0], SIZE)  # duplicate
    assert db.add(views[0], SIZE, filter_similar=False)
    for view in views:
        db.add(view, SIZE)
    assert 3 < len(db) <= len(views) + 2
    assert all(0 <= p <= 1 for p in db.progress().values())
    with pytest.raises(ValueError):
        db.add(views[0], (10, 10))


def test_outlier_rejected():
    """A view with badly detected corners is spotted and excluded from calibration."""
    board = Board("chessboard", 9, 6, 0.03)
    views = make_views(board, False, n=25)
    bad = views[3].corners
    bad[:, 0, 0] += np.random.default_rng(1).normal(0, 15, len(bad)).astype(np.float32)
    intrinsics = calibrate(views, SIZE, "plumb_bob", reject_outliers=True)
    assert 3 in intrinsics.rejected and intrinsics.views == 25
    assert intrinsics.rms < 0.5


def test_detect_rendered_chessboard():
    """All 54 inner corners are found on a drawn chessboard."""
    board = Board("chessboard", 9, 6, 0.03)
    img = np.full((600, 800), 255, np.uint8)
    s = 50
    for r in range(7):
        for c in range(10):
            if (r + c) % 2 == 0:
                img[50 + r * s:50 + (r + 1) * s, 100 + c * s:100 + (c + 1) * s] = 0
    det = board.detect(img)
    assert det is not None and len(det.ids) == 54


def test_detect_charuco():
    """All 24 corners are found on a generated ChArUco target."""
    board = Board("charuco", 7, 5, 0.04, 0.03)
    img = board.cv_charuco().generateImage((700, 500), marginSize=20)
    det = board.detect(img)
    assert det is not None and len(det.ids) == 24
