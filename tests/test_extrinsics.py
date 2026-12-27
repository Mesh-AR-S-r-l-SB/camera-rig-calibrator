"""Extrinsics: poses of the rig cameras, from the shared views to the camera file.

Synthetic data: a target is projected in cameras of known pose, which calibration must recover.
"""
from dataclasses import replace

import cv2
import numpy as np
import pytest
import yaml

from calibrator.extrinsics_session import HOLD_TIME, TARGET_VIEWS, ExtrinsicsSession
from calibrator.models import Extrinsics, Intrinsics
from calibrator.storage.rig import Camera, RigStore
from calibrator.storage.settings import Settings
from calibrator.vision.board import Board, Detection
from calibrator.vision.extrinsics import calibrate_rig

SIZE = (1280, 960)
K = np.array([[900.0, 0, 640], [0, 900, 480], [0, 0, 1]])
PINHOLE = Intrinsics("plumb_bob", SIZE, K, np.array([-0.25, 0.08, 0.001, -0.001, 0.0]), 0.2)
FISHEYE = Intrinsics("equidistant", SIZE, K * [[0.6], [0.6], [1]] + [[0, 0, 256], [0, 0, 192], [0] * 3],
                     np.array([0.05, -0.02, 0.01, -0.005]), 0.2)
INTRINSICS = {"left": PINHOLE, "middle": FISHEYE, "right": PINHOLE}
BOARD = Board("chessboard", 9, 6, 0.03)


def look_at(position, target=(0, 0, 1.0), roll=0.0):
    """Rotation and position of a camera that looks at a point, in the reference frame."""
    z = np.subtract(target, position)
    z = z / np.linalg.norm(z)
    x = np.cross([0, 1, 0], z)
    x /= np.linalg.norm(x)
    R = np.column_stack([x, np.cross(z, x), z]) @ cv2.Rodrigues(np.array([0, 0, roll]))[0]
    return R, np.array(position, float)


POSES = {"left": (np.eye(3), np.zeros(3)), "middle": look_at([0.5, 0.1, 0.1]),
         "right": look_at([1.0, -0.1, 0.5], roll=0.4)}


def project(name, points):
    """Pixels of points given in the reference frame."""
    R, t = POSES[name]
    intrinsics = INTRINSICS[name]
    local = ((points - t) @ R).reshape(1, -1, 3)
    fn = cv2.fisheye.projectPoints if intrinsics.is_fisheye else cv2.projectPoints
    return fn(local, np.zeros(3), np.zeros(3), intrinsics.K,
              intrinsics.distortion_coefficients)[0].reshape(-1, 1, 2)


def make_views(n=20, seed=0, noise=0.1):
    """The target in random poses, seen by all the cameras."""
    rng = np.random.default_rng(seed)
    points = BOARD.object_points().astype(float)
    points -= points.mean(axis=0)
    views = []
    while len(views) < n:
        # facing the middle camera, more or less
        R = cv2.Rodrigues(np.array([0, -0.5, 0]) + rng.uniform(-0.4, 0.4, 3))[0]
        placed = points @ R.T + [*rng.uniform(-0.12, 0.12, 2), rng.uniform(0.9, 1.2)]
        view = {name: project(name, placed) for name in POSES}
        if all((p >= 0).all() and (p < SIZE).all() for p in view.values()):
            views.append({name: Detection(BOARD, (p + rng.normal(0, noise, p.shape)).astype(np.float32),
                                          np.arange(len(p))) for name, p in view.items()})
    return views


def check_poses(poses, reference="left"):
    """Every pose of the result matches the simulated one, within 2 mm and 0.2 degrees."""
    R0, t0 = POSES[reference]
    for name, pose in poses.items():
        R, t = POSES[name]
        assert np.linalg.norm(pose.translation - R0.T @ (t - t0)) < 0.002, name
        angle = np.linalg.norm(cv2.Rodrigues(pose.rotation.T @ R0.T @ R)[0])
        assert np.degrees(angle) < 0.2, name


@pytest.mark.parametrize("reference", ["left", "right"])
def test_poses_are_recovered(reference):
    """Position and orientation of three cameras, one of them fisheye, are recovered whatever the reference camera."""
    poses = calibrate_rig(INTRINSICS, make_views(), reference)
    assert set(poses) == set(POSES) and all(p.rms < 0.3 for p in poses.values())
    assert np.array_equal(poses[reference].rotation, np.eye(3))
    assert not poses[reference].translation.any()
    check_poses(poses, reference)


def test_cameras_are_chained():
    """Two cameras that never see the target together are linked through a third one; one that shares no views is left out."""
    views = make_views(24)
    chained = [{n: d for n, d in v.items() if n != ("right" if i % 2 else "left")}
               for i, v in enumerate(views)]
    poses = calibrate_rig(INTRINSICS, chained, "left")
    assert set(poses) == set(POSES)
    check_poses(poses)
    apart = [{n: d for n, d in v.items() if n != "right"} for v in views]
    assert set(calibrate_rig(INTRINSICS, apart, "left")) == {"left", "middle"}
    with pytest.raises(ValueError):
        calibrate_rig(INTRINSICS, apart, "right")


def test_outlier_detections_are_rejected():
    """Detections that disagree with the others are dropped, with few of the good ones, and do not affect the poses."""
    views = make_views()
    for i in (3, 11):
        views[i]["right"] = Detection(BOARD, views[i]["right"].corners + np.float32([40, 0]),
                                      views[i]["right"].ids)
    poses = calibrate_rig(INTRINSICS, views, "left")
    assert 2 <= sum(p.rejected for p in poses.values()) <= 6
    assert all(p.views == 20 and p.rms < 0.3 for p in poses.values())
    check_poses(poses)
    assert calibrate_rig(INTRINSICS, views, "left", reject_outliers=False)["right"].rms > 1


@pytest.mark.parametrize("seen_by", [("left", "middle", "right"), ("right",)])
def test_poses_are_in_the_frame_of_the_origin_view(seen_by):
    """The world starts on the first point of the target of the chosen view, with y out of its printed side."""
    R = cv2.Rodrigues(np.array([0.3, -0.6, 0.2]))[0]
    origin = np.array([-0.1, -0.05, 1.0])
    points = BOARD.object_points() @ R.T + origin
    last = {n: Detection(BOARD, project(n, points).astype(np.float32), np.arange(len(points)))
            for n in seen_by}
    poses = calibrate_rig(INTRINSICS, [*make_views(), last], "left", origin=20)
    world = np.column_stack([R[:, 0], -R[:, 2], R[:, 1]])  # its axes, in the simulation
    assert set(poses) == set(POSES)
    for name, pose in poses.items():
        Rc, tc = POSES[name]
        assert np.linalg.norm(pose.translation - world.T @ (tc - origin)) < 0.005, name
        angle = np.linalg.norm(cv2.Rodrigues(pose.rotation.T @ world.T @ Rc)[0])
        assert np.degrees(angle) < 0.3, name


def test_the_origin_survives_outlier_rejection():
    """Outliers in the origin view are dropped, but not all of its detections."""
    views = make_views()
    views[5]["right"] = Detection(BOARD, views[5]["right"].corners + np.float32([40, 0]),
                                  views[5]["right"].ids)
    poses = calibrate_rig(INTRINSICS, views, "left", origin=5)
    assert set(poses) == set(POSES) and all(p.rms < 0.3 for p in poses.values())


def draw(board, side=40):
    """The printed target, face on, with the position of its points."""
    cells = np.indices((board.rows + 1, board.cols + 1)).sum(axis=0) % 2
    sheet = np.kron(cells * 255, np.ones((side, side))).astype(np.uint8)
    return cv2.copyMakeBorder(sheet, side, side, side, side, cv2.BORDER_CONSTANT, value=255)


@pytest.mark.parametrize("cols, rows", [(9, 6), (6, 9), (7, 4)])
def test_points_do_not_depend_on_the_camera_roll(cols, rows):
    """The same corner of a chessboard gets the same number even if a camera is rotated."""
    board = Board("chessboard", cols, rows, 0.03)
    side = 40
    sheet = draw(board, side)
    h, w = sheet.shape
    expected = (board.object_points()[:, :2] / board.square + 2) * side - 0.5
    for angle in range(0, 360, 30):
        M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1)
        M[:, 2] += 300 - np.array([w, h]) / 2
        image = cv2.warpAffine(sheet, M, (600, 600), borderValue=255)
        found = board.detect(image).corners.reshape(-1, 2)
        assert np.abs(found - (expected @ M[:, :2].T + M[:, 2])).max() < 1.5, angle


def test_symmetric_targets_are_refused():
    """A target that looks the same upside down is not accepted, with an explanation."""
    assert Board("charuco", 7, 5, 0.04, 0.03).has_orientation
    assert Board("acircles", 4, 11, 0.02).has_orientation
    assert not Board("circles", 9, 6, 0.02).has_orientation
    session = ExtrinsicsSession(RigStore(), Settings(cols=8, rows=6))
    assert session.update_board()[1] and session.board is None
    session.settings.cols = 9
    assert session.update_board() == (True, "") and session.board is not None


# ---------------------------------------------------------------- Session
@pytest.fixture
def session(tmp_path):
    """A session on a rig with the three cameras, plus one without intrinsics."""
    store = RigStore(tmp_path / "cameras.yaml")
    for i, (name, intrinsics) in enumerate(INTRINSICS.items()):
        store.put(name, Camera(str(i)).with_intrinsics(intrinsics))
    store.put("new", Camera("3"))
    session = ExtrinsicsSession(store, Settings(square_mm=30.0, path=tmp_path / "s.yaml"))
    session.update_board()
    session.open()
    return session


IMAGE = np.zeros((SIZE[1], SIZE[0], 3), np.uint8)


def show(session, view, start, names=None):
    """Holds the target still in front of the cameras; returns the answers of the session."""
    return [session.add(name, IMAGE, view[name], start + dt)
            for dt in (0.0, HOLD_TIME / 2, HOLD_TIME + 0.01) for name in names or view]


def test_views_need_a_still_target_and_two_cameras(session):
    """A view is taken once, when at least two cameras have seen the target still for a while."""
    assert list(session.cameras) == ["left", "middle", "right"]
    view, other = make_views(2, noise=0)
    assert not any(added for added, _ in show(session, view, 0, ["left"]))
    answers = show(session, view, 10)
    assert not any(added for added, _ in answers[:6]) and session.unsaved
    count = len(session.views)
    assert count >= 1
    assert not any(added for added, _ in show(session, view, 12)) and len(session.views) == count
    # always moving: never taken
    session.reset()
    for i in range(20):
        shifted = {n: Detection(BOARD, d.corners + np.float32(3 * i), d.ids) for n, d in other.items()}
        assert not any(session.add(n, IMAGE, d, 20 + i / 5)[0] for n, d in shifted.items())
    with pytest.raises(ValueError):
        session.add("left", IMAGE[:480], view["left"], 30)


def test_result_is_saved_in_the_rig(session):
    """The poses are written in the camera file and read back; a camera left out loses the old one."""
    store = session.store
    store.put_extrinsics({"new": Extrinsics(0.5)})
    session.settings.accept_all = True
    for i, view in enumerate(make_views(TARGET_VIEWS)):
        assert not session.ready
        show(session, view, 10 * i)
    assert not session.ready  # without an origin the frame is not the wanted one
    set_origin(session, make_views(1, seed=1)[0], 200)
    job = session.next_job()
    assert session.next_job() is None and session.accept(job, job())
    assert session.ready and session.missing == ["new"]
    session.save()
    assert not session.unsaved
    cameras = RigStore(store.path).cameras
    assert cameras["new"].extrinsics is None
    for name, pose in session.poses.items():
        saved = cameras[name].extrinsics
        assert np.array_equal(saved.rotation, pose.rotation)
        assert np.array_equal(saved.translation, pose.translation)
        assert saved.rms == pose.rms and cameras[name].status.startswith("Calibrated")
    entry = yaml.safe_load(store.path.read_text(encoding="utf-8"))["cameras"]["right"]
    assert len(entry["extrinsics"]["rotation_matrix"]["data"]) == 9
    assert len(entry["extrinsics"]["translation"]) == 3


def set_origin(session, view, start, names=None):
    """Sets the origin on the target held still."""
    session.setting_origin = True
    assert any(added for added, _ in show(session, view, start, names))
    assert not session.setting_origin


def test_setting_the_origin_voids_the_result(session):
    """A result in the previous frame is discarded; one camera is enough to give the new one."""
    session.settings.accept_all = True
    views = make_views(5)
    for i, view in enumerate(views[:4]):
        show(session, view, 10 * i)
    job = session.next_job()
    set_origin(session, views[4], 50, ["right"])
    assert not session.accept(job, job()) and not session.poses
    assert session.reference == "right" and session.view_count("right") == session.view_count("left")
    job = session.next_job()
    assert session.accept(job, job()) and set(session.poses) == set(POSES)


def test_only_valid_intrinsics_are_used(tmp_path):
    """Cameras that need a new intrinsic calibration do not take part."""
    camera = Camera().with_intrinsics(PINHOLE)
    assert camera.has_valid_intrinsics
    assert not Camera().has_valid_intrinsics
    assert not replace(camera, resolution=(640, 480)).has_valid_intrinsics
    assert not replace(camera, source="1", calibrated_source="0").has_valid_intrinsics
