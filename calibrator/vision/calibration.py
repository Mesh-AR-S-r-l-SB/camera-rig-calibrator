"""Intrinsic calibration from the samples, and evaluation of the result."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import cv2
import numpy as np

from ..i18n import tr
from .board import Board, Detection
from .samples import Sample

MIN_SAMPLES = 8  # outlier rejection never goes below this number of views

MODELS = {
    "plumb_bob": "Pinhole - 5 coefficients (plumb_bob)",
    "rational_polynomial": "Pinhole - 8 coefficients (rational)",
    "equidistant": "Fisheye (equidistant)",
}


@dataclass
class Calibration:
    """Camera matrix, distortion and errors of a calibration."""

    model: str
    image_size: tuple[int, int]
    K: np.ndarray
    D: np.ndarray
    rms: float
    view_errors: list[float]
    used: list[int]                 # indices of the samples used
    rejected: list[int] = field(default_factory=list)

    @property
    def fisheye(self) -> bool:
        return self.model == "equidistant"

    def new_camera_matrix(self, alpha: float = 0.0) -> np.ndarray:
        if self.fisheye:
            return cv2.fisheye.estimateNewCameraMatrixForUndistortRectify(
                self.K, self.D, self.image_size, np.eye(3), balance=alpha)
        P, _ = cv2.getOptimalNewCameraMatrix(self.K, self.D, self.image_size, alpha)
        return P

    def rectify_maps(self, alpha: float = 0.0):
        P = self.new_camera_matrix(alpha)
        init = (cv2.fisheye.initUndistortRectifyMap if self.fisheye
                else cv2.initUndistortRectifyMap)
        return init(self.K, self.D, np.eye(3), P, self.image_size, cv2.CV_16SC2)

    def undistort_points(self, pts: np.ndarray, alpha: float = 0.0) -> np.ndarray:
        P = self.new_camera_matrix(alpha)
        fn = cv2.fisheye.undistortPoints if self.fisheye else cv2.undistortPoints
        return fn(pts.reshape(-1, 1, 2).astype(np.float64), self.K, self.D,
                  R=np.eye(3), P=P).reshape(-1, 2)


def _solve_pinhole(obj, img, size, model):
    flags = cv2.CALIB_RATIONAL_MODEL if model == "rational_polynomial" else 0
    n = 8 if model == "rational_polynomial" else 5
    rms, K, D, rv, tv = cv2.calibrateCamera(obj, img, size, None, None, flags=flags)
    errors = []
    for o, i, r, t in zip(obj, img, rv, tv):
        proj, _ = cv2.projectPoints(o, r, t, K, D)
        errors.append(float(np.sqrt(np.mean(np.sum((proj - i) ** 2, axis=2)))))
    return rms, K, D.ravel()[:n].copy(), errors


def _solve_fisheye(obj, img, size):
    """Also returns the indices (into obj) of the views kept, without the ill-conditioned ones."""
    obj64 = [o.reshape(1, -1, 3).astype(np.float64) for o in obj]
    img64 = [i.reshape(1, -1, 2).astype(np.float64) for i in img]
    keep = list(range(len(obj)))
    flags = (cv2.fisheye.CALIB_RECOMPUTE_EXTRINSIC | cv2.fisheye.CALIB_FIX_SKEW
             | cv2.fisheye.CALIB_CHECK_COND)
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER, 100, 1e-7)
    while True:
        K, D = np.zeros((3, 3)), np.zeros((4, 1))
        try:
            rms, K, D, rv, tv = cv2.fisheye.calibrate(
                [obj64[i] for i in keep], [img64[i] for i in keep], size, K, D,
                flags=flags, criteria=criteria)
            break
        except cv2.error as exc:
            match = re.search(r"input array (\d+)", str(exc))
            if not match or len(keep) <= MIN_SAMPLES:
                raise
            keep.pop(int(match.group(1)))
    errors = []
    for i, r, t in zip(keep, rv, tv):
        proj, _ = cv2.fisheye.projectPoints(obj64[i], r, t, K, D)
        errors.append(float(np.sqrt(np.mean(np.sum(
            (proj.reshape(-1, 2) - img64[i].reshape(-1, 2)) ** 2, axis=1)))))
    return rms, K, D.ravel().copy(), errors, keep


def calibrate(board: Board, samples: list[Sample], image_size: tuple[int, int],
              model: str = "plumb_bob", reject_outliers: bool = True) -> Calibration:
    """Solves for the intrinsics, optionally dropping outlier views."""
    if model not in MODELS:
        raise ValueError(tr("Unknown model: {model}").format(model=model))
    if len(samples) < 3:
        raise ValueError(tr("At least 3 views are needed"))
    points = board.object_points()
    obj = [points[s.detection.ids].reshape(-1, 1, 3) for s in samples]
    img = [s.detection.corners for s in samples]
    used = list(range(len(samples)))
    rejected: list[int] = []

    while True:
        o, i = [obj[k] for k in used], [img[k] for k in used]
        if model == "equidistant":
            rms, K, D, errors, keep = _solve_fisheye(o, i, image_size)
            rejected += [used[k] for k in range(len(used)) if k not in keep]
            used = [used[k] for k in keep]
        else:
            rms, K, D, errors = _solve_pinhole(o, i, image_size, model)
        if not reject_outliers:
            break
        # Drop the views clearly worse than the others, then recalibrate.
        threshold = max(1.0, 2.5 * float(np.median(errors)))
        bad = [k for k, e in zip(used, errors) if e > threshold]
        if not bad or len(used) - len(bad) < MIN_SAMPLES:
            break
        rejected += bad
        used = [k for k in used if k not in bad]

    if not (np.isfinite(K).all() and np.isfinite(D).all()):
        raise ValueError(tr("Calibration does not converge: collect more varied views"))
    return Calibration(model, image_size, K, D, float(rms), errors, used, sorted(rejected))


def linear_error(board: Board, det: Detection, calib: Calibration) -> float | None:
    """RMS (px) distance of the rectified points from the line fitted to their row."""
    if board.pattern == "acircles":
        cols = board.cols
    else:
        cols = board.cols - 1 if board.pattern == "charuco" else board.cols
    pts = calib.undistort_points(det.corners)
    residuals: list[float] = []
    for row in np.unique(det.ids // cols):
        line = pts[det.ids // cols == row]
        if len(line) < 3:
            continue
        centered = line - line.mean(axis=0)
        normal = np.linalg.svd(centered, full_matrices=False)[2][1]
        residuals.extend(centered @ normal)
    if not residuals:
        return None
    return float(np.sqrt(np.mean(np.square(residuals))))
