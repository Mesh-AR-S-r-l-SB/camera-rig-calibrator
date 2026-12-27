"""Extrinsic calibration: poses of the rig cameras from views of a target they share.

A transform (R, t) named `b_from_a` takes the coordinates of a point in a to those in b.

The world frame is given by the target in one view, the origin view: it starts at the first point
of the target, with x to the right of the print, y out of the printed side and z towards the bottom
of the print. With the target on the floor y is up.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import cv2
import numpy as np

from ..i18n import tr
from ..models import Extrinsics, Intrinsics
from .board import Detection

MIN_SHARED = 3        # views two cameras must share for their relative pose to be trusted
MIN_POINTS = 6        # points of the target a camera must see
_MAX_CANDIDATES = 15  # views tried to find the first estimate of a relative pose
# Rotation from the axes of the world to the ones of the target in the origin view
_TARGET_FROM_WORLD = np.array([[1.0, 0, 0], [0, 0, 1], [0, -1, 0]])

Transform = tuple[np.ndarray, np.ndarray]  # rotation (3,3), translation (3,) in metres
View = Mapping[str, Detection]             # the target at one moment, by camera name


# ------------------------------------------------------------------- Links
def _shared_views(views: Sequence[View]) -> dict[tuple[str, str], int]:
    """How many views each ordered pair of cameras has in common."""
    counts: dict[tuple[str, str], int] = {}
    for view in views:
        for a in view:
            for b in view:
                if a != b:
                    counts[a, b] = counts.get((a, b), 0) + 1
    return counts


def _links(views: Sequence[View], reference: str) -> list[tuple[str, str]]:
    """The (known, new) pairs that reach every linked camera, through the most shared views."""
    counts = {pair: n for pair, n in _shared_views(views).items() if n >= MIN_SHARED}
    reached, path = {reference}, []
    while True:
        steps = {(a, b): n for (a, b), n in counts.items() if a in reached and b not in reached}
        if not steps:
            return path
        step = max(steps, key=steps.get)
        path.append(step)
        reached.add(step[1])


def linked_cameras(views: Sequence[View], reference: str) -> set[str]:
    """The cameras whose pose can be found with respect to `reference`, itself included."""
    return {reference, *(new for _, new in _links(views, reference))}


# ---------------------------------------------------------------- Geometry
def _compose(c_from_b: Transform, b_from_a: Transform) -> Transform:
    return c_from_b[0] @ b_from_a[0], c_from_b[0] @ b_from_a[1] + c_from_b[1]


def _inverse(transform: Transform) -> Transform:
    R, t = transform
    return R.T, -R.T @ t


def _project(intrinsics: Intrinsics, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pixels (N,2) of points in the camera frame, and their derivatives (N,2,3)."""
    zero = np.zeros(3)
    if intrinsics.is_fisheye:
        pixels, J = cv2.fisheye.projectPoints(
            points.reshape(1, -1, 3), zero, zero, intrinsics.K, intrinsics.distortion_coefficients)
        J = J[:, 11:14]
    else:
        pixels, J = cv2.projectPoints(
            points.reshape(-1, 1, 3), zero, zero, intrinsics.K, intrinsics.distortion_coefficients)
        J = J[:, 3:6]
    return pixels.reshape(-1, 2), J.reshape(-1, 2, 3)


def _cross_matrices(points: np.ndarray) -> np.ndarray:
    """(N,3,3) matrices M with M @ w = points × w."""
    x, y, z = points.T
    o = np.zeros_like(x)
    return np.stack([o, -z, y, z, o, -x, -y, x, o], axis=1).reshape(-1, 3, 3)


@dataclass(eq=False)
class _Observation:
    """The target seen by one camera in one view."""

    camera: str
    view: int
    intrinsics: Intrinsics
    points: np.ndarray            # (N,3), on the target
    pixels: np.ndarray            # (N,2)
    candidates: list[Transform]   # camera_from_target: a flat target can have two

    def error(self, camera_from_target: Transform) -> float:
        """RMS distance in pixels between the points seen and the ones expected."""
        R, t = camera_from_target
        points = self.points @ R.T + t
        if (points[:, 2] <= 0).any():
            return float("inf")
        distances = _project(self.intrinsics, points)[0] - self.pixels
        return float(np.sqrt(np.mean(np.sum(distances ** 2, axis=1))))


def _observe(camera: str, view: int, intrinsics: Intrinsics, det: Detection) -> _Observation | None:
    """The observation with its possible poses, None if they cannot be found."""
    points = det.board.object_points()[det.ids].astype(np.float64)
    pixels = det.corners.reshape(-1, 2).astype(np.float64)
    if len(points) < MIN_POINTS:
        return None
    undistort = cv2.fisheye.undistortPoints if intrinsics.is_fisheye else cv2.undistortPoints
    try:
        flat = undistort(pixels.reshape(-1, 1, 2), intrinsics.K, intrinsics.distortion_coefficients)
        _, rvecs, tvecs, _ = cv2.solvePnPGeneric(
            points.reshape(-1, 1, 3), flat, np.eye(3), None, flags=cv2.SOLVEPNP_IPPE)
    except cv2.error:
        return None
    observation = _Observation(camera, view, intrinsics, points, pixels, [])
    for rvec, tvec in zip(rvecs, tvecs):
        pose = cv2.Rodrigues(rvec)[0], tvec.ravel()
        if np.isfinite(observation.error(pose)):
            observation.candidates.append(pose)
    return observation if observation.candidates else None


# ---------------------------------------------------------- First estimate
def _relative_pose(a: list[_Observation], b: list[_Observation]) -> Transform:
    """b_from_a: among the poses given by the single views, the one that suits them all best."""
    step = max(1, len(a) // _MAX_CANDIDATES)
    pairs = list(zip(a, b))[::step]
    best, best_error = None, float("inf")
    for seen_a, seen_b in pairs:
        for a_from_target in seen_a.candidates:
            for b_from_target in seen_b.candidates:
                b_from_a = _compose(b_from_target, _inverse(a_from_target))
                error = float(np.median([
                    min(other_b.error(_compose(b_from_a, pose)) for pose in other_a.candidates)
                    for other_a, other_b in pairs]))
                if best is None or error < best_error:
                    best, best_error = b_from_a, error
    return best


def _first_estimate(observations: list[_Observation], path: list[tuple[str, str]],
                    reference: str) -> tuple[dict[str, Transform], dict[int, Transform]]:
    """camera_from_reference by camera, and reference_from_target by view."""
    seen: dict[str, dict[int, _Observation]] = {}
    for o in observations:
        seen.setdefault(o.camera, {})[o.view] = o
    cameras = {reference: (np.eye(3), np.zeros(3))}
    for known, new in path:
        common = sorted(seen[known].keys() & seen[new].keys())
        relative = _relative_pose([seen[known][v] for v in common],
                                  [seen[new][v] for v in common])
        cameras[new] = _compose(relative, cameras[known])

    targets = {}
    for view in sorted({o.view for o in observations}):
        group = [o for o in observations if o.view == view]
        poses = [_compose(_inverse(cameras[o.camera]), pose)
                 for o in group for pose in o.candidates]
        targets[view] = min(poses, key=lambda pose: sum(
            o.error(_compose(cameras[o.camera], pose)) for o in group))
    return cameras, targets


# -------------------------------------------------------------- Refinement
def _moved(transform: Transform, delta: np.ndarray) -> Transform:
    """The transform after a small rotation (first 3 values) and translation (last 3)."""
    return cv2.Rodrigues(delta[:3])[0] @ transform[0], transform[1] + delta[3:]


def _refine(observations: list[_Observation], cameras: dict[str, Transform],
            targets: dict[int, Transform], reference: str, iterations: int = 100):
    """Moves cameras and targets together to minimise the reprojection error.

    Levenberg-Marquardt; the reference camera does not move.
    """
    blocks = {("camera", name): 6 * i
              for i, name in enumerate(n for n in cameras if n != reference)}
    blocks.update({("view", view): 6 * (len(blocks) + i) for i, view in enumerate(targets)})
    size = 6 * len(blocks)

    def cost(cams, tgts) -> float:
        return sum(len(o.points) * o.error(_compose(cams[o.camera], tgts[o.view])) ** 2
                   for o in observations)

    def equations() -> tuple[np.ndarray, np.ndarray]:
        H, g = np.zeros((size, size)), np.zeros(size)
        for o in observations:
            (Rc, tc), (Rv, tv) = cameras[o.camera], targets[o.view]
            on_target = o.points @ Rv.T               # rotated as in the reference frame
            rotated = (on_target + tv) @ Rc.T         # rotated as in the camera frame
            pixels, J = _project(o.intrinsics, rotated + tc)
            residuals = (pixels - o.pixels).ravel()
            J_view = np.concatenate([-J @ Rc @ _cross_matrices(on_target), J @ Rc], axis=2)
            parts = [(blocks["view", o.view], J_view.reshape(-1, 6))]
            if o.camera != reference:
                J_cam = np.concatenate([-J @ _cross_matrices(rotated), J], axis=2)
                parts.append((blocks["camera", o.camera], J_cam.reshape(-1, 6)))
            for i, Ji in parts:
                g[i:i + 6] += Ji.T @ residuals
                for j, Jj in parts:
                    H[i:i + 6, j:j + 6] += Ji.T @ Jj
        return H, g

    current, damping = cost(cameras, targets), 1e-3
    H, g = equations()
    for _ in range(iterations):
        try:
            delta = np.linalg.solve(H + damping * np.diag(np.diag(H) + 1e-9), -g)
        except np.linalg.LinAlgError:
            break
        new_cameras = {n: pose if n == reference
                       else _moved(pose, delta[(i := blocks["camera", n]):i + 6])
                       for n, pose in cameras.items()}
        new_targets = {v: _moved(pose, delta[(i := blocks["view", v]):i + 6])
                       for v, pose in targets.items()}
        new = cost(new_cameras, new_targets)
        if new < current:
            converged = current - new < 1e-9 * current
            cameras, targets, current = new_cameras, new_targets, new
            if converged:
                break
            damping = max(damping / 10, 1e-9)
            H, g = equations()
        else:
            damping *= 10
            if damping > 1e9:
                break
    return cameras, targets


# ------------------------------------------------------------- Calibration
def _as_views(observations: list[_Observation],
              origin: int | None = None) -> list[dict[str, _Observation]]:
    """The observations grouped by view, without the ones no other camera shares.

    The origin view stays even if a single camera sees it: it gives the world frame.
    """
    views: dict[int, dict[str, _Observation]] = {}
    for o in observations:
        views.setdefault(o.view, {})[o.camera] = o
    return [view for i, view in views.items() if len(view) > 1 or i == origin]


def calibrate_rig(intrinsics: Mapping[str, Intrinsics], views: Sequence[View], reference: str,
                  reject_outliers: bool = True,
                  origin: int | None = None) -> dict[str, Extrinsics]:
    """Poses of the cameras linked to `reference`, optionally dropping outlier detections.

    They are given in the world frame of the view `origin`, without one in the frame of
    `reference`.
    """
    observations = [o for i, view in enumerate(views) for name, det in view.items()
                    if (o := _observe(name, i, intrinsics[name], det))]
    linked = linked_cameras(_as_views(observations), reference)
    if len(linked) < 2:
        raise ValueError(tr("“{name}” shares too few views with the other cameras")
                         .format(name=reference))

    def keep(items: list[_Observation]) -> list[_Observation]:
        """The ones that say something on the linked cameras."""
        return [o for view in _as_views([o for o in items if o.camera in linked], origin)
                for o in view.values()]

    observations = keep(observations)
    given = Counter(o.camera for o in observations)
    while True:
        if origin is not None and all(o.view != origin for o in observations):
            raise ValueError(tr("The target at the origin cannot be used: set the origin again"))
        path = _links(_as_views(observations), reference)
        cameras, targets = _refine(
            observations, *_first_estimate(observations, path, reference), reference)
        errors = [o.error(_compose(cameras[o.camera], targets[o.view])) for o in observations]
        if not reject_outliers:
            break
        # Drop the detections clearly worse than the others, unless a camera would be cut off.
        # Only the worst of each view: it spoils the others, which may be good without it.
        threshold = max(1.0, 2.5 * float(np.median(errors)))
        worst: dict[int, float] = {}
        for o, e in zip(observations, errors):
            worst[o.view] = max(e, worst.get(o.view, threshold))
        # The origin view cannot be left without detections
        anchor = min(((e, i) for i, (o, e) in enumerate(zip(observations, errors))
                      if o.view == origin), default=(0, None))[1]
        good = keep([o for i, (o, e) in enumerate(zip(observations, errors))
                     if i == anchor or e <= threshold or e < worst[o.view]])
        if len(good) == len(observations) or \
                linked_cameras(_as_views(good), reference) != linked:
            break
        observations = good

    if not np.isfinite(errors).all():
        raise ValueError(tr("Calibration does not converge: collect more varied views"))

    reference_from_world = np.eye(3), np.zeros(3)
    if origin is not None:
        reference_from_world = _compose(targets[origin], (_TARGET_FROM_WORLD, np.zeros(3)))

    poses = {}
    for name in intrinsics:  # in the order of the rig
        if name in linked:
            R, t = _inverse(_compose(cameras[name], reference_from_world))
            own = [(len(o.points), e) for o, e in zip(observations, errors) if o.camera == name]
            rms = float(np.sqrt(sum(n * e * e for n, e in own) / sum(n for n, _ in own)))
            # + 0.0: no negative zeros
            poses[name] = Extrinsics(rms, R, t + 0.0, given[name], given[name] - len(own))
    return poses
