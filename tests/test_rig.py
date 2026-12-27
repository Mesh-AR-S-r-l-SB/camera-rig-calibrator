"""Rig: camera file, calibration status and settings.

Works on temporary files, without touching the configuration in `%LOCALAPPDATA%`.
"""
import numpy as np
import pytest

from calibrator.storage import camera_info, rig, settings
from calibrator.vision import calibration


def test_put_and_remove_camera(tmp_path):
    """Cameras are added to, overwritten in and removed from the file, even if the folder does not exist yet."""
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
    """A camera file that is unreadable or of unknown format raises an error and is left untouched."""
    path = tmp_path / "cameras.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        rig.put_camera(path, "cam", {})
    assert path.read_text(encoding="utf-8") == text


def test_rename_and_status(tmp_path):
    """Renaming a camera keeps its position and cannot overwrite another one; the status shown follows the available calibration."""
    path = tmp_path / "cameras.yaml"
    rig.put_camera(path, "a", {"source": "0", "resolution": [640, 480]})
    rig.put_camera(path, "b", {})
    rig.put_camera(path, "c", {"source": "0"}, old="a")
    assert list(rig.load(path)["cameras"]) == ["c", "b"]
    with pytest.raises(ValueError):
        rig.put_camera(path, "b", {}, old="c")
    calibrated = {"camera_matrix": {}, "image_width": 640, "image_height": 480, "rms": 0.2}
    assert rig.status({}) == "To calibrate"
    assert rig.status(calibrated) == "Intrinsics · 0.20 px"
    posed = {**calibrated, "extrinsics": {"rms": 0.48}}
    assert rig.status(posed) == "Calibrated · 0.48 px"
    assert rig.status_detail(posed) == "Intrinsics 0.20 px · Extrinsics 0.48 px"
    assert rig.status({**posed, "resolution": [1280, 720]}) == "Needs recalibration"


@pytest.mark.parametrize("changes, kept", [
    ({}, True), ({"source": "1"}, False), ({"resolution": [1280, 720]}, False),
    ({"calibrated_at": "2026-12-27"}, False)])
def test_extrinsics_dropped_when_setup_changes(tmp_path, changes, kept):
    """Extrinsics are kept while the camera is unchanged and dropped if source, resolution or calibration date change."""
    path = tmp_path / "cameras.yaml"
    entry = {"source": "0", "resolution": [640, 480], "extrinsics": {"rms": 0.4}}
    rig.put_camera(path, "a", entry)
    rig.put_camera(path, "b", {**entry, **changes}, old="a")
    assert ("extrinsics" in rig.load(path)["cameras"]["b"]) is kept


def test_source_change_needs_recalibration(tmp_path):
    """Changing the source keeps the calibration but asks for a new one, until the old source is restored or the camera is calibrated again."""
    path = tmp_path / "cameras.yaml"
    calibrated = {"source": "0", "camera_matrix": {}, "rms": 0.2, "calibrated_at": "2026-12-26"}

    def put(**changes):
        entry = rig.load(path)["cameras"]["a"]
        rig.put_camera(path, "a", {**entry, **changes})
        return rig.load(path)["cameras"]["a"]

    rig.put_camera(path, "a", calibrated)
    for source in ("1", "2"):
        entry = put(source=source)
        assert entry["calibrated_source"] == "0" and "camera_matrix" in entry
        assert rig.status(entry) == "Needs recalibration"
        assert rig.status_detail(entry) == "Source changed"
    entry = put(source="0")
    assert "calibrated_source" not in entry and rig.status(entry) == "Intrinsics · 0.20 px"
    put(source="1")
    entry = put(calibrated_at="2026-12-27")  # calibrated again, on the new source
    assert "calibrated_source" not in entry and rig.status(entry) == "Intrinsics · 0.20 px"


def test_settings_and_stored_calibration(tmp_path):
    """Settings are read back as saved (a corrupt file counts as empty) and a saved calibration reloads identical."""
    path = tmp_path / "calibrator.yaml"
    assert settings.load(path) == {}
    settings.save(path, {"cols": 7})
    assert settings.load(path) == {"cols": 7}
    path.write_text(":\n-[", encoding="utf-8")
    assert settings.load(path) == {}

    calib = calibration.Calibration("plumb_bob", (640, 480), np.eye(3) * 500, np.zeros(5), 0.2, [], [])
    back = camera_info.from_camera_info({**camera_info.camera_info(calib, "a"), "rms": 0.2})
    assert back.image_size == (640, 480) and back.rms == 0.2
    assert np.array_equal(back.K, calib.K) and np.array_equal(back.D, calib.D)


def test_camera_info_format():
    """A calibration is converted to the ROS camera_info fields, with matrices of the right size."""
    calib = calibration.Calibration("plumb_bob", (640, 480), np.eye(3) * 500, np.zeros(5), 0.2, [], [])
    info = camera_info.camera_info(calib, "cam")
    assert info["distortion_model"] == "plumb_bob" and info["camera_name"] == "cam"
    assert len(info["camera_matrix"]["data"]) == 9
    assert len(info["distortion_coefficients"]["data"]) == 5
    assert len(info["projection_matrix"]["data"]) == 12
