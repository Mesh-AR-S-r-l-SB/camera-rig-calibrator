"""Intrinsic calibration from the samples, and evaluation of the result."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

import cv2
import numpy as np

from ..i18n import tr
from ..storage.models import Intrinsics, Model, Pattern
from .board import Board, Detection
from .samples import Sample

MIN_SAMPLES = 8  # outlier rejection never goes below this number of views


@dataclass(frozen=True, eq=False)
class CalibrationResult:
    """What a calibration run produces from the samples."""

    intrinsics: Intrinsics
    used: list[int]      # indices of the samples used
    rejected: list[int]  # indices of the samples dropped
    linear_error: float = math.nan  # mean over the views used, after rectification

def new_camera_matrix(calib: Intrinsics, alpha: float = 0.0) -> np.ndarray:
    if calib.is_fisheye:
        return cv2.fisheye.estimateNewCameraMatrixForUndistortRectify(
            calib.K, calib.distortion_coefficients, calib.image_size, np.eye(3), balance=alpha)
    P, _ = cv2.getOptimalNewCameraMatrix(
        calib.K, calib.distortion_coefficients, calib.image_size, alpha)
    return P

def rectify_maps(calib: Intrinsics, alpha: float = 0.0):
    P = new_camera_matrix(calib, alpha)
    init = (cv2.fisheye.initUndistortRectifyMap if calib.is_fisheye
            else cv2.initUndistortRectifyMap)
    return init(calib.K, calib.distortion_coefficients, np.eye(3), P, calib.image_size,
                cv2.CV_16SC2)

def undistort_points(calib: Intrinsics, pts: np.ndarray, alpha: float = 0.0) -> np.ndarray:
    P = new_camera_matrix(calib, alpha)
    fn = cv2.fisheye.undistortPoints if calib.is_fisheye else cv2.undistortPoints
    return fn(pts.reshape(-1, 1, 2).astype(np.float64), calib.K, calib.distortion_coefficients,
              R=np.eye(3), P=P).reshape(-1, 2)


def _solve_pinhole(obj, img, size, model):
    flags = cv2.CALIB_RATIONAL_MODEL if model == Model.RATIONAL_POLYNOMIAL else 0
    n = 8 if model == Model.RATIONAL_POLYNOMIAL else 5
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
              model: Model = Model.PLUMB_BOB, reject_outliers: bool = True) -> CalibrationResult:
    """Solves for the intrinsics, optionally dropping outlier views."""
    if model not in set(Model):
        raise ValueError(tr("Unknown model: {model}").format(model=model))
    model = Model(model)
    if len(samples) < 3:
        raise ValueError(tr("At least 3 views are needed"))
    points = board.object_points()
    obj = [points[s.detection.ids].reshape(-1, 1, 3) for s in samples]
    img = [s.detection.corners for s in samples]
    used = list(range(len(samples)))
    rejected: list[int] = []

    while True:
        o, i = [obj[k] for k in used], [img[k] for k in used]
        if model == Model.EQUIDISTANT:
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
    calib = Intrinsics(model, image_size, K, D, float(rms))
    errors = [e for k in used
              if (e := linear_error(board, samples[k].detection, calib)) is not None]
    return CalibrationResult(calib, used, sorted(rejected),
                             float(np.mean(errors)) if errors else math.nan)


def linear_error(board: Board, det: Detection, calib: Intrinsics) -> float | None:
    """RMS (px) distance of the rectified points from the line fitted to their row."""
    if board.pattern == Pattern.ACIRCLES:
        cols = board.cols
    else:
        cols = board.cols - 1 if board.pattern == Pattern.CHARUCO else board.cols
    pts = undistort_points(calib, det.corners)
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
