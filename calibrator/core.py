"""Sample collection, calibration, evaluation and saving (no GUI)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import yaml

from .board import Board, Detection
from .i18n import tr

PARAM_NAMES = ["X", "Y", "Size", "Skew"]
PARAM_RANGES = (0.7, 0.7, 0.4, 0.5)  # required span, as in ROS
MIN_DIVERSITY = 0.2
ENOUGH_SAMPLES = 40
MIN_SAMPLES = 8

MODELS = {
    "plumb_bob": "Pinhole - 5 coefficients (plumb_bob)",
    "rational_polynomial": "Pinhole - 8 coefficients (rational)",
    "equidistant": "Fisheye (equidistant)",
}


@dataclass
class Sample:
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

    hull = cv2.convexHull(pts if board.pattern == "charuco" else quad.astype(np.float32))
    area = float(cv2.contourArea(hull))
    border = np.sqrt(area)
    px = np.clip((pts[:, 0].mean() - border / 2) / max(width - border, 1), 0, 1)
    py = np.clip((pts[:, 1].mean() - border / 2) / max(height - border, 1), 0, 1)
    p_size = min(1.0, np.sqrt(area / (width * height)))

    a, b, c = quad[0] - quad[1], quad[2] - quad[1], None
    cos = np.dot(a, b) / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-9)
    skew = min(1.0, 2.0 * abs(np.pi / 2 - np.arccos(np.clip(cos, -1, 1))))
    return float(px), float(py), float(p_size), float(skew)


class SampleDB:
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

    def good_enough(self) -> bool:
        if len(self) < MIN_SAMPLES:
            return False
        return len(self) >= ENOUGH_SAMPLES or all(v >= 1.0 for v in self.progress())


@dataclass
class Calibration:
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


def write_png(path: Path, image: np.ndarray):
    # cv2.imwrite fails on non-ASCII paths on Windows.
    ok, buf = cv2.imencode(".png", image)
    if not ok:
        raise OSError(tr("Cannot encode {path}").format(path=path))
    path.write_bytes(buf.tobytes())


def save_results(folder: str | Path, calib: Calibration, board: Board,
                 samples: list[Sample], name: str = "camera", alpha: float = 0.0) -> Path:
    """Creates a subfolder with ost.yaml, OpenCV parameters, a report and the images."""
    out = Path(folder) / f"calibration_{datetime.now():%Y%m%d_%H%M%S_%f}"
    (out / "images").mkdir(parents=True)

    (out / "ost.yaml").write_text(
        yaml.safe_dump(camera_info(calib, name, alpha), sort_keys=False,
                       default_flow_style=None), encoding="utf-8")

    fs = cv2.FileStorage("opencv.yaml", cv2.FILE_STORAGE_WRITE | cv2.FILE_STORAGE_MEMORY)
    fs.write("image_width", calib.image_size[0])
    fs.write("image_height", calib.image_size[1])
    fs.write("camera_matrix", calib.K)
    fs.write("dist_coeffs", calib.D)
    fs.write("distortion_model", calib.model)
    fs.write("rms", calib.rms)
    (out / "opencv.yaml").write_text(fs.releaseAndGetString(), encoding="utf-8")

    lines = [tr("Target: {pattern} {cols}x{rows}, side {side:g} mm").format(
                 pattern=board.pattern, cols=board.cols, rows=board.rows, side=board.square * 1000),
             tr("Model: {model}").format(model=calib.model),
             tr("RMS reprojection error: {rms:.4f} px").format(rms=calib.rms),
             tr("Views used: {used}, rejected: {rejected}").format(
                 used=len(calib.used), rejected=len(calib.rejected)), ""]
    errors = dict(zip(calib.used, calib.view_errors))
    for i, sample in enumerate(samples):
        state = f"{errors[i]:.4f} px" if i in errors else tr("rejected")
        lines.append(f"sample_{i:03d}.png  {state}")
        write_png(out / "images" / f"sample_{i:03d}.png", sample.image)
    (out / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
