"""Intrinsic calibration: collection of the views of the target, and calculation from them."""
from __future__ import annotations

import math
import re
from dataclasses import replace

import cv2
import numpy as np

from ..i18n import tr
from ..models import Intrinsics, Model, Pattern
from .board import Detection

PARAM_NAMES = ["X", "Y", "Size", "Skew"]
PARAM_RANGES = (0.7, 0.7, 0.4, 0.5)  # required span, as in ROS
MIN_DIVERSITY = 0.2
MIN_SAMPLES = 8  # outlier rejection never goes below this number of views


def _view_params(det: Detection, size: tuple[int, int]) -> tuple[float, ...] | None:
    """Normalised X and Y position, size and skew of the target."""
    width, height = size
    pts = det.corners.reshape(-1, 2)
    obj = det.board.object_points()[:, :2]
    # The 4 extremes of the target, via homography (works on a partial view too).
    H, _ = cv2.findHomography(obj[det.ids], pts)
    if H is None:
        return None
    (x0, y0), (x1, y1) = obj.min(axis=0), obj.max(axis=0)
    quad = cv2.perspectiveTransform(
        np.float32([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]).reshape(-1, 1, 2), H
    ).reshape(-1, 2)

    hull = cv2.convexHull(pts if det.board.pattern == Pattern.CHARUCO else quad.astype(np.float32))
    area = float(cv2.contourArea(hull))
    border = np.sqrt(area)
    px = np.clip((pts[:, 0].mean() - border / 2) / max(width - border, 1), 0, 1)
    py = np.clip((pts[:, 1].mean() - border / 2) / max(height - border, 1), 0, 1)
    p_size = min(1.0, np.sqrt(area / (width * height)))

    a, b = quad[0] - quad[1], quad[2] - quad[1]
    cos = np.dot(a, b) / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-9)
    skew = min(1.0, 2.0 * abs(np.pi / 2 - np.arccos(np.clip(cos, -1, 1))))
    return float(px), float(py), float(p_size), float(skew)


class SampleDB:
    """The views collected so far, without near duplicates."""

    def __init__(self):
        self.clear()

    def __len__(self):
        return len(self.detections)

    def clear(self):
        """Drops every view."""
        self.detections: list[Detection] = []
        self.image_size: tuple[int, int] | None = None
        self.coverage: np.ndarray | None = None  # mask of the image, 255 where views were taken
        self._params: list[tuple[float, ...]] = []

    def add(self, det: Detection, size: tuple[int, int], filter_similar: bool = True) -> bool:
        """Keeps a view, unless it is too similar to another; `size` is the one of the image."""
        if self.image_size is not None and size != self.image_size:
            raise ValueError(
                tr("Resolution changed from {old} to {new}: reset the samples before going on")
                .format(old=self.image_size, new=size))
        params = _view_params(det, size)
        if params is None:
            return False
        if filter_similar and any(
                sum(abs(a - b) for a, b in zip(params, other)) <= MIN_DIVERSITY
                for other in self._params):
            return False
        if self.coverage is None:
            self.image_size, self.coverage = size, np.zeros(size[::-1], np.uint8)
        cv2.fillConvexPoly(self.coverage, cv2.convexHull(det.corners.astype(np.int32)), 255)
        self.detections.append(det)
        self._params.append(params)
        return True

    def tint(self, image: np.ndarray):
        """Colours in green, on an image of the camera, the areas where views were taken."""
        if self.image_size == (image.shape[1], image.shape[0]):
            covered = self.coverage > 0
            image[covered] = (0.75 * image[covered] + 0.25 * np.array((0, 200, 0))).astype(np.uint8)

    def progress(self) -> dict[str, float]:
        """How much of each parameter the views cover, from 0 to 1, by its English name."""
        if not self._params:
            return dict.fromkeys(PARAM_NAMES, 0.0)
        p = np.array(self._params)
        low, high = p.min(axis=0), p.max(axis=0)
        low[2:] = 0.0  # for size and skew only the maximum counts
        return {name: float(min(1.0, span / required))
                for name, span, required in zip(PARAM_NAMES, high - low, PARAM_RANGES)}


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


def calibrate(views: list[Detection], image_size: tuple[int, int],
              model: Model = Model.PLUMB_BOB, reject_outliers: bool = True) -> Intrinsics:
    """Solves for the intrinsics, optionally dropping outlier views."""
    if model not in set(Model):
        raise ValueError(tr("Unknown model: {model}").format(model=model))
    model = Model(model)
    if len(views) < 3:
        raise ValueError(tr("At least 3 views are needed"))
    points = views[0].board.object_points()
    obj = [points[v.ids].reshape(-1, 1, 3) for v in views]
    img = [v.corners for v in views]
    used = list(range(len(views)))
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
    intrinsics = Intrinsics(model, image_size, K, D, float(rms))
    errors = [e for k in used
              if (e := linear_error(views[k], intrinsics)) is not None]
    return replace(intrinsics, views=len(views), rejected=tuple(sorted(rejected)),
                   linear_error=float(np.mean(errors)) if errors else math.nan)


def linear_error(det: Detection, intrinsics: Intrinsics) -> float | None:
    """RMS (px) distance of the rectified points from the line fitted to their row."""
    cols = det.board.cols - (det.board.pattern == Pattern.CHARUCO)  # points in a row
    pts = intrinsics.rectify_points(det.corners)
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
