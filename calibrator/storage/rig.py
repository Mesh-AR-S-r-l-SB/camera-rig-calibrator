"""Store of the rig cameras and their calibration (cameras.yaml).

Format: `version` and `cameras`, a dictionary name -> camera data:
`source` and `resolution`, plus, after calibration, the ROS camera_info fields,
`rms` and `calibrated_at`. If the source is changed afterwards, `calibrated_source`
keeps the one the calibration was made on. Extrinsic calibration adds `extrinsics`, with its own
`rms`, to every camera it includes.
"""
from __future__ import annotations

import os
from pathlib import Path

import yaml

from ..i18n import tr

VERSION = 1


def default_path() -> Path:
    """The camera file of the current user."""
    base = os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share"
    return Path(base) / "Mesh AR" / "cameras.yaml"


def resolution(entry: dict) -> tuple[int, int]:
    """Resolution requested from the camera, (0, 0) = automatic."""
    width, height = entry.get("resolution") or (entry.get("image_width") or 0,
                                                entry.get("image_height") or 0)
    return int(width), int(height)


def status(entry: dict) -> str:
    """The first missing step, or the error of the last completed one."""
    if "camera_matrix" not in entry:
        return tr("To calibrate")
    if source_changed(entry) or _resolution_changed(entry):
        return tr("Needs recalibration")
    if "extrinsics" in entry:
        label, rms = tr("Calibrated"), entry["extrinsics"].get("rms")
    else:
        label, rms = tr("Intrinsics"), entry.get("rms")
    return label if rms is None else f"{label} · {rms:.2f} px"


def status_detail(entry: dict) -> str:
    """Longer explanation of the status, for the tooltip."""
    if "camera_matrix" not in entry:
        return ""
    if source_changed(entry):
        return tr("Source changed")
    if _resolution_changed(entry):
        return tr("Resolution changed")
    errors = [(tr("Intrinsics"), entry.get("rms")),
              (tr("Extrinsics"), entry.get("extrinsics", {}).get("rms"))]
    return " · ".join(f"{label} {rms:.2f} px" for label, rms in errors if rms is not None)


def source_changed(entry: dict) -> bool:
    """True if the calibration was made on a source other than the current one."""
    return "calibrated_source" in entry and entry["calibrated_source"] != str(entry.get("source", "0"))


def _track_source(previous: dict, entry: dict) -> dict:
    """`entry` with `calibrated_source` set only while it differs from `source`."""
    calibrated = str(previous.get("calibrated_source", previous.get("source", "0")))
    same_calibration = ("camera_matrix" in entry
                        and previous.get("calibrated_at") == entry.get("calibrated_at"))
    entry = {k: v for k, v in entry.items() if k != "calibrated_source"}
    if same_calibration and str(entry.get("source", "0")) != calibrated:
        entry["calibrated_source"] = calibrated
    return entry


def _resolution_changed(entry: dict) -> bool:
    size = (entry.get("image_width"), entry.get("image_height"))
    return all(resolution(entry)) and resolution(entry) != size


def _setup(entry: dict) -> tuple:
    """What the pose depends on: if it changes, the extrinsics are no longer valid."""
    return str(entry.get("source", "0")), resolution(entry), entry.get("calibrated_at")


def load(path: Path) -> dict:
    """File contents; an empty rig if it does not exist, ValueError if it cannot be parsed."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"version": VERSION, "cameras": {}}
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError(tr("{path} is not valid YAML:\n{error}").format(path=path, error=exc)) from exc
    if data is None:
        data = {"version": VERSION}
    cameras = data.get("cameras", {}) if isinstance(data, dict) else None
    if not isinstance(cameras, dict) or data.get("version") != VERSION \
            or not all(isinstance(c, dict) for c in cameras.values()):
        raise ValueError(tr("{path} is not a camera file (version {version})").format(
            path=path, version=VERSION))
    data["cameras"] = {str(k): c for k, c in cameras.items()}
    return data


def save(path: Path, data: dict):
    """Writes the whole file, creating the folder if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(yaml.safe_dump(data, sort_keys=False, default_flow_style=None,
                                  allow_unicode=True), encoding="utf-8")
    os.replace(tmp, path)  # atomic: the file is never left half-written


# The file is re-read on every change, so that edits made meanwhile are not lost.
def put_camera(path: Path, name: str, entry: dict, old: str | None = None):
    """Adds or updates a camera; with `old` renames it, keeping its position."""
    data = load(path)
    cameras = data["cameras"]
    previous = cameras.get(name if old is None else old)
    if previous is not None:
        if _setup(previous) != _setup(entry):
            entry = {k: v for k, v in entry.items() if k != "extrinsics"}
        entry = _track_source(previous, entry)
    if old is not None and old != name:
        if name in cameras:
            raise ValueError(tr("Camera “{name}” already exists").format(name=name))
        data["cameras"] = {name if k == old else k: c for k, c in cameras.items()}
        if "camera_name" in entry:
            entry = {**entry, "camera_name": name}
    data["cameras"][name] = entry
    save(path, data)


def remove_camera(path: Path, name: str):
    """Removes a camera; does nothing if it is not there."""
    data = load(path)
    if data["cameras"].pop(name, None) is not None:
        save(path, data)
