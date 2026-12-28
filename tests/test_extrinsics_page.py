"""Extrinsics page: the whole flow in the real window, from simulated cameras to the saved poses."""
import os
import time

import cv2
import numpy as np
import pytest
from PySide6 import QtCore, QtWidgets

from calibrator import extrinsics_session, session
from calibrator.extrinsics_session import ExtrinsicsSession
from calibrator.intrinsics_session import IntrinsicsSession
from calibrator.models import Intrinsics
from calibrator.storage.rig import Camera, RigStore
from calibrator.storage.settings import Settings
from calibrator.ui.main_window import MainWindow

SIZE = (640, 480)
K = np.array([[550.0, 0, 320], [0, 550, 240], [0, 0, 1]])
SQUARE = 0.03
BASELINES = {"0": 0.0, "1": 0.15, "2": 0.3}  # metres to the right of the first camera, by source


class Scene:
    """A chessboard in front of parallel cameras; it can be moved while they are being read."""

    def __init__(self):
        side = 40
        cells = np.indices((7, 10)).sum(axis=0) % 2
        self.sheet = cv2.copyMakeBorder(
            np.kron(cells * 255, np.ones((side, side))).astype(np.uint8),
            side, side, side, side, cv2.BORDER_CONSTANT, value=255)
        self.scale = SQUARE / side
        self.rng = np.random.default_rng(0)
        self.visible = True
        self.move()

    def move(self):
        """Puts the target in another pose that every camera sees whole."""
        h, w = self.sheet.shape
        corners = np.array([[0, 0, 0], [w, 0, 0], [w, h, 0], [0, h, 0.0]]) * self.scale
        while True:
            R = cv2.Rodrigues(self.rng.uniform(-0.6, 0.6, 3))[0]
            t = [0.15, 0, 0] + self.rng.uniform([-0.2, -0.2, 0.7], [0.2, 0.2, 1.3]) \
                - R @ corners.mean(axis=0)
            seen = [(corners @ R.T + t - [x, 0, 0]) @ K.T for x in BASELINES.values()]
            pixels = np.concatenate([p[:, :2] / p[:, 2:] for p in seen])
            if (pixels > 2).all() and (pixels < np.array(SIZE) - 2).all():
                self.pose = R, t
                return

    def image(self, source):
        if not self.visible:
            return np.full((SIZE[1], SIZE[0], 3), 90, np.uint8)
        R, t = self.pose
        H = K @ np.column_stack([R[:, 0], R[:, 1], t - [BASELINES[source], 0, 0]]) \
            @ np.diag([self.scale, self.scale, 1])
        gray = cv2.warpPerspective(self.sheet, H, SIZE, borderValue=90)
        return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


@pytest.fixture
def app(monkeypatch):
    if "cv2" in os.environ.get("QT_QPA_PLATFORM_PLUGIN_PATH", ""):
        monkeypatch.delenv("QT_QPA_PLATFORM_PLUGIN_PATH")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_full_flow(app, tmp_path, monkeypatch):
    """Three simulated cameras see a moving target: the window collects the views, finds where the cameras are from the origin and saves them."""
    scene = Scene()

    class FakeSource:
        def __init__(self, spec, width=0, height=0):
            self.spec = spec

        def read(self):
            time.sleep(0.005)
            return scene.image(self.spec)

        def close(self):
            pass

    monkeypatch.setattr(session, "CameraSource", FakeSource)
    monkeypatch.setattr(extrinsics_session, "HOLD_TIME", 0.2)
    questions = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", lambda *args: (
        questions.append(args[2]), QtWidgets.QMessageBox.Yes)[1])

    store = RigStore(tmp_path / "cameras.yaml")
    settings = Settings(square_mm=SQUARE * 1000, accept_all=True, path=tmp_path / "s.yaml")
    intrinsics = Intrinsics("plumb_bob", SIZE, K, np.zeros(5), 0.2)
    window = MainWindow(store, IntrinsicsSession(store, settings),
                        ExtrinsicsSession(store, settings))
    assert not window.rig_page.calibrate_btn.isEnabled()
    for name, source in zip("abc", BASELINES):
        store.put(name, Camera(source).with_intrinsics(intrinsics))
    window.rig_page.reload()
    window.show()
    window.rig_page.calibrate_btn.click()
    page = window.extrinsics_page
    assert window.pages.currentWidget() is page and list(page.tiles) == ["a", "b", "c"]

    def wait(condition):
        end = time.monotonic() + 60
        while not condition():
            assert time.monotonic() < end, page.state.text()
            app.processEvents(QtCore.QEventLoop.AllEvents, 50)

    page.origin_btn.click()
    R, t = scene.pose  # of the sheet, whose first inner corner is two squares in
    while not page.save_btn.isEnabled():
        count = len(page.session.views)
        scene.visible = True
        wait(lambda: len(page.session.views) > count or page.save_btn.isEnabled())
        # Out of sight meanwhile: left still, it would be taken again and again, and on a slow machine
        # a new calibration would start before the previous one ends
        scene.visible = False
        wait(lambda: page.calib_thread is None)
        assert count < 60
        scene.move()
    if os.environ.get("IC_SCREENSHOT"):
        window.grab().save(os.environ["IC_SCREENSHOT"])
    page.save_btn.click()

    assert window.pages.currentWidget() is window.rig_page and not page.tiles and not questions
    for name, x in zip("abc", BASELINES.values()):
        camera = RigStore(store.path).cameras[name]
        on_target = R.T @ ([x, 0, 0] - t) - [2 * SQUARE, 2 * SQUARE, 0]
        to_world = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]])
        assert np.abs(camera.extrinsics.translation - to_world @ on_target).max() < 0.008
        assert np.abs(camera.extrinsics.rotation - to_world @ R.T).max() < 0.008
        assert camera.status.startswith(("Calibrated", "Calibrata"))

    rig = window.rig_page
    assert rig.view_btn.isEnabled()
    rig.view_btn.click()
    assert rig.contents.currentWidget() is rig.view and list(rig.view.cameras) == ["a", "b", "c"]
    assert not rig.view.grab().isNull() and not rig.edit_btn.isEnabled()
    rig.view_btn.click()
    assert rig.contents.currentWidget() is rig.table
    window.close()
