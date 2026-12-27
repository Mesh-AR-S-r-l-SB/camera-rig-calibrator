"""Conversion between a Calibration and the ROS camera_info fields."""
from __future__ import annotations

import numpy as np

from ..i18n import tr
from ..vision.calibration import MODELS, Calibration


def _matrix(m: np.ndarray, rows: int, cols: int) -> dict:
    return {"rows": rows, "cols": cols, "data": [float(v) for v in np.ravel(m)]}


def camera_info(calib: Calibration, name: str, alpha: float = 0.0) -> dict:
    """Dictionary in the ROS camera_info YAML format."""
    P = np.zeros((3, 4))
    P[:, :3] = calib.new_camera_matrix(alpha)
    return {
        "image_width": calib.image_size[0],
        "image_height": calib.image_size[1],
        "camera_name": name,
        "camera_matrix": _matrix(calib.K, 3, 3),
        "distortion_model": calib.model,
        "distortion_coefficients": _matrix(calib.D, 1, calib.D.size),
        "rectification_matrix": _matrix(np.eye(3), 3, 3),
        "projection_matrix": _matrix(P, 3, 4),
    }


def from_camera_info(info: dict) -> Calibration:
    """Inverse of camera_info (without per-view errors, which are not saved)."""
    model = info["distortion_model"]
    if model not in MODELS:
        raise ValueError(tr("Unknown model: {model}").format(model=model))
    rms = info.get("rms")
    return Calibration(
        model, (int(info["image_width"]), int(info["image_height"])),
        np.array(info["camera_matrix"]["data"], float).reshape(3, 3),
        np.array(info["distortion_coefficients"]["data"], float),
        float("nan") if rms is None else float(rms), [], [])
