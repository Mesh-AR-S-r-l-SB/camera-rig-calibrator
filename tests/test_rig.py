"""Rig: camera file, calibration status and settings.

Works on temporary files, without touching the configuration in `%LOCALAPPDATA%`.
"""
from dataclasses import replace

import numpy as np
import pytest
import yaml

from calibrator.storage.models import Intrinsics
from calibrator.storage.rig import Camera, Extrinsics, RigStore
from calibrator.storage.settings import Settings


def intrinsics(rms=0.2):
    return Intrinsics("plumb_bob", (640, 480), np.eye(3) * 500, np.zeros(5), rms)


def calibrated(**values):
    camera = Camera().with_intrinsics(intrinsics(), intrinsics().K)
    return replace(camera, **values)


def stored(path, name):
    return yaml.safe_load(path.read_text(encoding="utf-8"))["cameras"][name]


def test_put_and_remove_camera(tmp_path):
    """Cameras are added to, overwritten in and removed from the file, even if the folder does not exist yet."""
    store = RigStore(tmp_path / "Mesh AR" / "cameras.yaml")
    assert store.cameras == {}
    store.put("sinistra", Camera("1"))
    store.put("destra", Camera("2"))
    store.put("sinistra", Camera("3"))
    assert store.cameras == {"sinistra": Camera("3"), "destra": Camera("2")}
    store.remove("destra")
    assert list(store.cameras) == ["sinistra"]
    assert RigStore(store.path).cameras == store.cameras


def test_failed_write_changes_nothing(tmp_path, monkeypatch):
    """If the file cannot be written, the cameras in memory stay as they were."""
    store = RigStore(tmp_path / "cameras.yaml")
    store.put("a", Camera())

    def fail(*_):
        raise OSError("disk full")

    monkeypatch.setattr("calibrator.storage.rig.write_yaml", fail)
    for change in (lambda: store.put("b", Camera()), lambda: store.put("c", Camera(), old="a"),
                   lambda: store.remove("a")):
        with pytest.raises(OSError):
            change()
        assert list(store.cameras) == ["a"]


@pytest.mark.parametrize("text", [":\n-[", "- 1\n", "version: 2\ncameras: {}\n",
                                  "version: 1\ncameras: {a: 3}\n"])
def test_invalid_file_is_not_overwritten(tmp_path, text):
    """A camera file that is unreadable or of unknown format raises an error and is left untouched."""
    path = tmp_path / "cameras.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        RigStore(path).put("cam", Camera())
    assert path.read_text(encoding="utf-8") == text


def test_invalid_camera_is_isolated(tmp_path):
    """A camera with invalid data does not affect the others, is rewritten as read and is repaired by a new calibration."""
    path = tmp_path / "cameras.yaml"
    broken = {"source": "2", "camera_matrix": {}, "calibrated_source": "0", "note": "left"}
    path.write_text(yaml.safe_dump({"version": 1, "cameras": {"a": broken, "b": {"source": "1"}}}),
                    encoding="utf-8")
    store = RigStore(path)
    camera = store.cameras["a"]
    assert camera.status == "Invalid data" and camera.status_detail
    assert camera.source == "2" and not camera.is_calibrated
    assert store.cameras["b"] == Camera("1")
    store.put("c", camera, old="a")
    assert stored(path, "c") == broken
    store.put("c", store.cameras["c"].with_setup("3", (640, 480)))
    assert stored(path, "c") == {**broken, "source": "3", "resolution": [640, 480]}
    store.put("c", store.cameras["c"].with_intrinsics(intrinsics(), intrinsics().K))
    camera = RigStore(path).cameras["c"]
    assert camera.error is None and camera.status == "Intrinsics · 0.20 px"
    assert camera.extra == {"note": "left"}


def test_rename_and_status(tmp_path):
    """Renaming a camera keeps its position and cannot overwrite another one; the status shown follows the available calibration."""
    store = RigStore(tmp_path / "cameras.yaml")
    store.put("a", calibrated())
    store.put("b", Camera())
    store.put("c", store.cameras["a"], old="a")
    assert list(store.cameras) == ["c", "b"]
    assert stored(store.path, "c")["camera_name"] == "c"
    with pytest.raises(ValueError):
        store.put("b", Camera(), old="c")
    assert Camera().status == "To calibrate"
    assert calibrated().status == "Intrinsics · 0.20 px"
    posed = calibrated(extrinsics=Extrinsics(0.48))
    assert posed.status == "Calibrated · 0.48 px"
    assert posed.status_detail == "Intrinsics 0.20 px · Extrinsics 0.48 px"
    assert replace(posed, resolution=(1280, 720)).status == "Needs recalibration"


@pytest.mark.parametrize("changes, kept", [
    ({}, True), ({"source": "1"}, False), ({"resolution": (1280, 720)}, False),
    ({"calibrated_at": "2026-12-27"}, False)])
def test_extrinsics_dropped_when_setup_changes(tmp_path, changes, kept):
    """Extrinsics are kept while the camera is unchanged and dropped if source, resolution or calibration date change."""
    store = RigStore(tmp_path / "cameras.yaml")
    camera = calibrated(extrinsics=Extrinsics(0.4))
    store.put("a", camera)
    store.put("b", replace(camera, **changes), old="a")
    assert (store.cameras["b"].extrinsics is not None) is kept


def test_source_change_needs_recalibration(tmp_path):
    """Changing the source keeps the calibration but asks for a new one, until the old source is restored or the camera is calibrated again."""
    store = RigStore(tmp_path / "cameras.yaml")

    def put(**changes):
        store.put("a", replace(store.cameras["a"], **changes))
        return store.cameras["a"]

    store.put("a", calibrated(calibrated_at="2026-12-26"))
    for source in ("1", "2"):
        camera = put(source=source)
        assert camera.calibrated_source == "0" and camera.is_calibrated
        assert camera.status == "Needs recalibration"
        assert camera.status_detail == "Source changed"
    camera = put(source="0")
    assert camera.calibrated_source is None and camera.status == "Intrinsics · 0.20 px"
    put(source="1")
    camera = put(calibrated_at="2026-12-27")  # calibrated again, on the new source
    assert camera.calibrated_source is None and camera.status == "Intrinsics · 0.20 px"


def test_unknown_keys_are_rewritten(tmp_path):
    """Keys the application does not know survive reading and writing the file."""
    path = tmp_path / "cameras.yaml"
    path.write_text("version: 1\nrig: lab\ncameras:\n"
                    "  a: {source: '0', note: left, extrinsics: {rms: 0.4, pose: [1, 2]}}\n",
                    encoding="utf-8")
    store = RigStore(path)
    store.put("b", Camera())
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data["rig"] == "lab" and data["cameras"]["a"]["note"] == "left"
    assert data["cameras"]["a"]["extrinsics"] == {"rms": 0.4, "pose": [1, 2]}


def test_settings_and_stored_calibration(tmp_path):
    """Settings are read back as saved (a corrupt file counts as empty) and a saved calibration reloads identical."""
    path = tmp_path / "calibrator.yaml"
    assert Settings.load(path) == Settings()
    Settings.load(path).update(cols=7)
    settings = Settings.load(path)
    settings.update(rows=5)
    assert settings == Settings.load(path) == Settings(cols=7, rows=5)
    with pytest.raises(TypeError):
        settings.update(colz=7)
    path.write_text("cols: abc\nmodel: unknown\nrows: '4'\n", encoding="utf-8")
    assert Settings.load(path) == Settings(rows=4)
    path.write_text(":\n-[", encoding="utf-8")
    assert Settings.load(path) == Settings()

    calib = Intrinsics("plumb_bob", (640, 480), np.eye(3) * 500, np.zeros(5), 0.2)
    store = RigStore(tmp_path / "cameras.yaml")
    store.put("a", Camera().with_intrinsics(calib, calib.K))
    back = RigStore(store.path).cameras["a"].intrinsics
    assert back.image_size == (640, 480) and back.rms == 0.2
    assert np.array_equal(back.K, calib.K)
    assert np.array_equal(back.distortion_coefficients, calib.distortion_coefficients)


def test_camera_info_format(tmp_path):
    """A calibration is converted to the ROS camera_info fields, with matrices of the right size."""
    calib = Intrinsics("plumb_bob", (640, 480), np.eye(3) * 500, np.zeros(5), 0.2)
    store = RigStore(tmp_path / "cameras.yaml")
    store.put("cam", Camera().with_intrinsics(calib, calib.K))
    info = stored(store.path, "cam")
    assert info["distortion_model"] == "plumb_bob" and info["camera_name"] == "cam"
    assert len(info["camera_matrix"]["data"]) == 9
    assert len(info["distortion_coefficients"]["data"]) == 5
    assert len(info["projection_matrix"]["data"]) == 12
