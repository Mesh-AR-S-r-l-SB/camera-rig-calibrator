"""Collection of the views of the target, and how well they cover the parameters."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from ..i18n import tr
from ..storage.models import Pattern
from .board import Board, Detection

PARAM_NAMES = ["X", "Y", "Size", "Skew"]
PARAM_RANGES = (0.7, 0.7, 0.4, 0.5)  # required span, as in ROS
MIN_DIVERSITY = 0.2


@dataclass
class Sample:
    """A view of the target kept for calibration."""

    detection: Detection
    params: tuple[float, float, float, float]
    image: np.ndarray  # grayscale image


def view_params(board: Board, det: Detection, size: tuple[int, int]):
    """Normalised X and Y position, size and skew of the target."""
    width, height = size
    pts = det.corners.reshape(-1, 2)
    obj = board.object_points()[:, :2]
    # The 4 extremes of the target, via homography (works on a partial view too).
    H, _ = cv2.findHomography(obj[det.ids], pts)
    if H is None:
        return None
    (x0, y0), (x1, y1) = obj.min(axis=0), obj.max(axis=0)
    quad = cv2.perspectiveTransform(
        np.float32([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]).reshape(-1, 1, 2), H
    ).reshape(-1, 2)

    hull = cv2.convexHull(pts if board.pattern == Pattern.CHARUCO else quad.astype(np.float32))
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
        self.samples: list[Sample] = []
        self.image_size: tuple[int, int] | None = None

    def __len__(self):
        return len(self.samples)

    def clear(self):
        self.samples.clear()
        self.image_size = None

    def add(self, board: Board, det: Detection, gray: np.ndarray,
            filter_similar: bool = True) -> bool:
        size = (gray.shape[1], gray.shape[0])
        if self.image_size is not None and size != self.image_size:
            raise ValueError(
                tr("Resolution changed from {old} to {new}: reset the samples before going on")
                .format(old=self.image_size, new=size))
        params = view_params(board, det, size)
        if params is None:
            return False
        if filter_similar and any(
                sum(abs(a - b) for a, b in zip(params, s.params)) <= MIN_DIVERSITY
                for s in self.samples):
            return False
        self.image_size = size
        self.samples.append(Sample(det, params, gray.copy()))
        return True

    def progress(self) -> list[float]:
        if not self.samples:
            return [0.0] * 4
        p = np.array([s.params for s in self.samples])
        low, high = p.min(axis=0), p.max(axis=0)
        low[2:] = 0.0  # for size and skew only the maximum counts
        return [float(min(1.0, (high[i] - low[i]) / PARAM_RANGES[i])) for i in range(4)]
