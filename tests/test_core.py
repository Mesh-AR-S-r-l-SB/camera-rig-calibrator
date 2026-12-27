"""Calibration: target detection, samples, solving and saving.

Synthetic data: the target is projected with a known camera, which calibration must recover.
"""
import cv2
import numpy as np
import pytest

from calibrator import core
from calibrator.board import Board, Detection, Detector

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
    samples = []
    while len(samples) < n:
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
        det = Detection(pts, np.arange(len(obj)))
        params = core.view_params(board, det, SIZE)
        samples.append(core.Sample(det, params, np.zeros(SIZE[::-1], np.uint8)))
    return samples


@pytest.mark.parametrize("model,fisheye,dist", [
    ("plumb_bob", False, D_PINHOLE), ("rational_polynomial", False, D_PINHOLE),
    ("equidistant", True, D_FISH)])
def test_calibration_recovers_intrinsics(model, fisheye, dist):
    """From simulated views of a known camera, calibration recovers focal length and optical centre (within 5 px) with RMS below 0.5 px. Repeated for the three distortion models."""
    board = Board("chessboard", 9, 6, 0.03)
    samples = make_views(board, fisheye)
    calib = core.calibrate(board, samples, SIZE, model)
    assert calib.rms < 0.5
    assert abs(calib.K[0, 0] - 900) < 5 and abs(calib.K[1, 1] - 900) < 5
    assert abs(calib.K[0, 2] - 640) < 5 and abs(calib.K[1, 2] - 480) < 5
    err = core.linear_error(board, samples[0].detection, calib)
    assert err is not None and err < 0.5


def test_sample_db_diversity_and_progress():
    """Sample collection drops duplicate poses (when the filter is on), keeps progress between 0 and 1 and rejects images of a different resolution."""
    board = Board("chessboard", 9, 6, 0.03)
    samples = make_views(board, False, n=60)
    db = core.SampleDB()
    gray = np.zeros(SIZE[::-1], np.uint8)
    assert db.add(board, samples[0].detection, gray)
    assert not db.add(board, samples[0].detection, gray)  # duplicate
    assert db.add(board, samples[0].detection, gray, filter_similar=False)
    for s in samples:
        db.add(board, s.detection, gray)
    assert 3 < len(db) <= len(samples) + 2
    assert all(0 <= p <= 1 for p in db.progress())
    with pytest.raises(ValueError):
        db.add(board, samples[0].detection, np.zeros((10, 10), np.uint8))


def test_outlier_rejected():
    """A view with badly detected corners is spotted and excluded from calibration."""
    board = Board("chessboard", 9, 6, 0.03)
    samples = make_views(board, False, n=25)
    bad = samples[3].detection.corners
    bad[:, 0, 0] += np.random.default_rng(1).normal(0, 15, len(bad)).astype(np.float32)
    calib = core.calibrate(board, samples, SIZE, "plumb_bob", reject_outliers=True)
    assert 3 in calib.rejected
    assert calib.rms < 0.5


def test_detect_rendered_chessboard():
    """All 54 inner corners are found on a drawn chessboard."""
    board = Board("chessboard", 9, 6, 0.03)
    img = np.full((600, 800), 255, np.uint8)
    s = 50
    for r in range(7):
        for c in range(10):
            if (r + c) % 2 == 0:
                img[50 + r * s:50 + (r + 1) * s, 100 + c * s:100 + (c + 1) * s] = 0
    det = Detector(board).detect(img)
    assert det is not None and len(det.ids) == 54


def test_detect_charuco():
    """All 24 corners are found on a generated ChArUco target."""
    board = Board("charuco", 7, 5, 0.04, 0.03)
    img = board.cv_charuco().generateImage((700, 500), marginSize=20)
    det = Detector(board).detect(img)
    assert det is not None and len(det.ids) == 24


def test_save_results(tmp_path):
    """Saving writes `ost.yaml` (ROS format, with matrices of the right size), `opencv.yaml` and the sample images."""
    import yaml
    board = Board("chessboard", 9, 6, 0.03)
    samples = make_views(board, False, n=12)
    calib = core.calibrate(board, samples, SIZE, "plumb_bob")
    out = core.save_results(tmp_path, calib, board, samples, "cam")
    info = yaml.safe_load((out / "ost.yaml").read_text())
    assert info["distortion_model"] == "plumb_bob"
    assert len(info["camera_matrix"]["data"]) == 9
    assert len(info["distortion_coefficients"]["data"]) == 5
    assert len(info["projection_matrix"]["data"]) == 12
    assert (out / "opencv.yaml").exists() and (out / "images" / "sample_000.png").exists()
