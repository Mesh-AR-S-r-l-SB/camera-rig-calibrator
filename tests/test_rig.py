import numpy as np
import pytest

from calibrator import core, rig, settings


def test_put_and_remove_camera(tmp_path):
    path = tmp_path / "Mesh AR" / "cameras.yaml"
    assert rig.load(path)["cameras"] == {}
    rig.put_camera(path, "sinistra", {"image_width": 1280})
    rig.put_camera(path, "destra", {"image_width": 640})
    rig.put_camera(path, "sinistra", {"image_width": 1920})
    assert rig.load(path)["cameras"] == {"sinistra": {"image_width": 1920},
                                         "destra": {"image_width": 640}}
    rig.remove_camera(path, "destra")
    assert list(rig.load(path)["cameras"]) == ["sinistra"]


@pytest.mark.parametrize("text", [":\n-[", "- 1\n", "version: 2\ncameras: {}\n",
                                  "version: 1\ncameras: {a: 3}\n"])
def test_invalid_file_is_not_overwritten(tmp_path, text):
    path = tmp_path / "cameras.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        rig.put_camera(path, "cam", {})
    assert path.read_text(encoding="utf-8") == text


def test_rename_and_status(tmp_path):
    path = tmp_path / "cameras.yaml"
    rig.put_camera(path, "a", {"source": "0", "resolution": [640, 480]})
    rig.put_camera(path, "b", {})
    rig.put_camera(path, "c", {"source": "0"}, old="a")
    assert list(rig.load(path)["cameras"]) == ["c", "b"]
    with pytest.raises(ValueError):
        rig.put_camera(path, "b", {}, old="c")
    calibrated = {"camera_matrix": {}, "image_width": 640, "image_height": 480, "rms": 0.2}
    assert rig.status({}) == "Da calibrare"
    assert rig.status(calibrated) == "Intrinseci · 0.20 px"
    posed = {**calibrated, "extrinsics": {"rms": 0.48}}
    assert rig.status(posed) == "Calibrata · 0.48 px"
    assert rig.status_detail(posed) == "Intrinseci 0.20 px · Estrinseci 0.48 px"
    assert rig.status({**posed, "resolution": [1280, 720]}) == "Da ricalibrare"


@pytest.mark.parametrize("changes, kept", [
    ({}, True), ({"source": "1"}, False), ({"resolution": [1280, 720]}, False),
    ({"calibrated_at": "2026-12-27"}, False)])
def test_extrinsics_dropped_when_setup_changes(tmp_path, changes, kept):
    path = tmp_path / "cameras.yaml"
    entry = {"source": "0", "resolution": [640, 480], "extrinsics": {"rms": 0.4}}
    rig.put_camera(path, "a", entry)
    rig.put_camera(path, "b", {**entry, **changes}, old="a")
    assert ("extrinsics" in rig.load(path)["cameras"]["b"]) is kept


def test_settings_and_stored_calibration(tmp_path):
    path = tmp_path / "calibrator.yaml"
    assert settings.load(path) == {}
    settings.save(path, {"cols": 7})
    assert settings.load(path) == {"cols": 7}
    path.write_text(":\n-[", encoding="utf-8")
    assert settings.load(path) == {}

    calib = core.Calibration("plumb_bob", (640, 480), np.eye(3) * 500, np.zeros(5), 0.2, [], [])
    back = core.from_camera_info({**core.camera_info(calib, "a"), "rms": 0.2})
    assert back.image_size == (640, 480) and back.rms == 0.2
    assert np.array_equal(back.K, calib.K) and np.array_equal(back.D, calib.D)
