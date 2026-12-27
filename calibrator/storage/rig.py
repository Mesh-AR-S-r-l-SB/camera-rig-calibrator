"""Store of the rig cameras and their calibration (cameras.yaml).

Format: `version` and `cameras`, a dictionary name -> camera data:
`source` and `resolution`, plus, after calibration, the ROS camera_info fields,
`rms` and `calibrated_at`. If the source is changed afterwards, `calibrated_source`
keeps the one the calibration was made on. Extrinsic calibration adds `extrinsics` to every camera
it includes: the pose of the camera (`rotation_matrix`, and `translation` in metres) and its own
`rms`. A point X of the camera is at rotation_matrix @ X + translation in the world, whose origin
is on the target as placed when calibrating, with y out of it (see vision/extrinsics.py).
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from types import MappingProxyType

import numpy as np
import yaml

from ..i18n import tr
from ..models import Extrinsics, Intrinsics, Model
from .files import data_folder, write_yaml

VERSION = 1
# Keys of an entry that a new calibration replaces or voids
_CALIBRATION_KEYS = ("image_width", "image_height", "camera_name", "camera_matrix",
                     "distortion_model", "distortion_coefficients", "rectification_matrix",
                     "projection_matrix", "rms", "calibrated_at", "calibrated_source",
                     "extrinsics")


@dataclass(frozen=True, eq=False)
class Camera:
    """A camera of the rig."""

    source: str = "0"                     # webcam index or stream URL
    resolution: tuple[int, int] = (0, 0)  # requested from the camera, (0, 0) = automatic
    intrinsics: Intrinsics | None = None
    rectification: np.ndarray | None = None  # 3x3, of the calibration
    projection: np.ndarray | None = None     # 3x4, of the rectified image
    calibrated_at: str | None = None
    calibrated_source: str | None = None     # set only if `source` was changed afterwards
    extrinsics: Extrinsics | None = None
    extra: dict = field(default_factory=dict)  # unknown keys of the file, rewritten as read
    # Why the data in the file is invalid; then `extra` is the whole entry, rewritten as read.
    error: str | None = None

    def __eq__(self, other):
        """Cameras are equal if they are stored the same: arrays cannot be compared with ==."""
        if not isinstance(other, Camera):
            return NotImplemented
        return _camera_to_dict(self, "") == _camera_to_dict(other, "")

    @property
    def is_calibrated(self) -> bool:
        return self.intrinsics is not None

    @property
    def source_changed(self) -> bool:
        """True if the calibration was made on a source other than the current one."""
        return self.calibrated_source is not None and self.calibrated_source != self.source

    @property
    def has_valid_intrinsics(self) -> bool:
        """True if the calibration can be used with the current source and resolution."""
        return (self.error is None and self.is_calibrated
                and not self.source_changed and not self._resolution_changed)

    @property
    def status(self) -> str:
        """The first missing step, or the error of the last completed one."""
        if self.error is not None:
            return tr("Invalid data")
        if not self.is_calibrated:
            return tr("To calibrate")
        if self.source_changed or self._resolution_changed:
            return tr("Needs recalibration")
        if self.extrinsics is not None:
            label, rms = tr("Calibrated"), self.extrinsics.rms
        else:
            label, rms = tr("Intrinsics"), self._intrinsics_rms
        return label if rms is None else f"{label} · {rms:.2f} px"

    @property
    def status_detail(self) -> str:
        """Longer explanation of the status, for the tooltip."""
        if self.error is not None:
            return self.error
        if not self.is_calibrated:
            return ""
        if self.source_changed:
            return tr("Source changed")
        if self._resolution_changed:
            return tr("Resolution changed")
        errors = [(tr("Intrinsics"), self._intrinsics_rms),
                  (tr("Extrinsics"), self.extrinsics.rms if self.extrinsics else None)]
        return " · ".join(f"{label} {rms:.2f} px" for label, rms in errors if rms is not None)

    def with_setup(self, source: str, resolution: tuple[int, int]) -> Camera:
        """The same camera with another source and requested resolution."""
        extra = self.extra
        if self.error is not None:
            extra = {**extra, "source": source, "resolution": list(resolution)}
        return replace(self, source=source, resolution=resolution, extra=extra)

    def with_intrinsics(self, intrinsics: Intrinsics, alpha: float = 0.0) -> Camera:
        """The same camera with a calibration made now.

        `alpha` is the scale of the rectified image, see Intrinsics.
        """
        # without how it went, which is not stored
        stored = Intrinsics(intrinsics.model, intrinsics.image_size, intrinsics.K,
                            intrinsics.distortion_coefficients, intrinsics.rms)
        projection = np.zeros((3, 4))
        projection[:, :3] = intrinsics.new_camera_matrix(alpha)
        extra = self.extra
        if self.error is not None:
            extra = {k: v for k, v in extra.items() if k not in _CALIBRATION_KEYS}
        return replace(
            self, resolution=intrinsics.image_size, intrinsics=stored, rectification=np.eye(3),
            projection=projection, calibrated_source=None, extra=extra, error=None,
            calibrated_at=datetime.now().astimezone().isoformat(timespec="seconds"))

    def with_extrinsics(self, extrinsics: Extrinsics | None) -> Camera:
        """The same camera with another pose, or none."""
        extra = self.extra
        if self.error is not None:
            extra = {k: v for k, v in extra.items() if k != "extrinsics"}
        return replace(self, extrinsics=extrinsics, extra=extra)

    @property
    def _intrinsics_rms(self) -> float | None:
        return None if self.intrinsics is None else self.intrinsics.rms

    @property
    def _resolution_changed(self) -> bool:
        return (self.intrinsics is not None and all(self.resolution)
                and self.resolution != self.intrinsics.image_size)

    @property
    def _setup(self) -> tuple:
        """What the pose depends on: if it changes, the extrinsics are no longer valid."""
        return self.source, self.resolution, self.calibrated_at

    def _replacing(self, previous: Camera) -> Camera:
        """This camera as stored over `previous`.

        The extrinsics are dropped if the setup changed, and `calibrated_source` is set
        only while the source differs from the one of the calibration.
        """
        calibrated = previous.calibrated_source or previous.source
        same_calibration = self.is_calibrated and previous.calibrated_at == self.calibrated_at
        extra = self.extra
        if self.error is not None and previous._setup != self._setup:
            extra = {k: v for k, v in extra.items() if k != "extrinsics"}
        return replace(
            self,
            extra=extra,
            extrinsics=self.extrinsics if previous._setup == self._setup else None,
            calibrated_source=(calibrated if same_calibration and self.source != calibrated
                               else None))


def _matrix(m: np.ndarray, rows: int, cols: int) -> dict:
    return {"rows": rows, "cols": cols, "data": [float(v) for v in np.ravel(m)]}


def _array(matrix: dict, *shape: int) -> np.ndarray:
    return np.array(matrix["data"], float).reshape(shape)


def _extrinsics_from_dict(data: dict) -> Extrinsics:
    extra = dict(data)
    rms = extra.pop("rms", None)
    rotation = extra.pop("rotation_matrix", None)
    translation = extra.pop("translation", None)
    return Extrinsics(
        None if rms is None else float(rms),
        None if rotation is None else _array(rotation, 3, 3),
        None if translation is None else np.array(translation, float).reshape(3), extra=extra)


def _extrinsics_to_dict(extrinsics: Extrinsics) -> dict:
    data = dict(extrinsics.extra)
    if extrinsics.rotation is not None:
        data["rotation_matrix"] = _matrix(extrinsics.rotation, 3, 3)
    if extrinsics.translation is not None:
        data["translation"] = [float(v) for v in extrinsics.translation]
    if extrinsics.rms is not None:
        data["rms"] = extrinsics.rms
    return data


def _camera_from_dict(data: dict) -> Camera:
    """A camera as written in the file; KeyError, TypeError or ValueError if invalid."""
    extra = dict(data)
    source = str(extra.pop("source", "0"))
    resolution = extra.pop("resolution", None)
    calibrated = {}
    if "camera_matrix" in extra:
        extra.pop("camera_name", None)  # written from the name of the camera
        size = int(extra.pop("image_width")), int(extra.pop("image_height"))
        resolution = resolution or size
        rms = extra.pop("rms", None)
        rectification = extra.pop("rectification_matrix", None)
        projection = extra.pop("projection_matrix", None)
        calibrated_at = extra.pop("calibrated_at", None)
        calibrated_source = extra.pop("calibrated_source", None)
        calibrated = {
            "intrinsics": Intrinsics(
                Model(extra.pop("distortion_model")), size,
                _array(extra.pop("camera_matrix"), 3, 3),
                _array(extra.pop("distortion_coefficients"), -1),
                None if rms is None else float(rms)),
            "rectification": None if rectification is None else _array(rectification, 3, 3),
            "projection": None if projection is None else _array(projection, 3, 4),
            "calibrated_at": None if calibrated_at is None else str(calibrated_at),
            "calibrated_source": None if calibrated_source is None else str(calibrated_source)}
    extrinsics = extra.pop("extrinsics", None)
    if extrinsics is not None:
        extrinsics = _extrinsics_from_dict(extrinsics)
    width, height = resolution or (0, 0)
    return Camera(source, (int(width), int(height)), extrinsics=extrinsics, extra=extra,
                  **calibrated)


def _invalid_camera(data: dict, error: Exception) -> Camera:
    """A camera whose data cannot be read: only source and resolution are taken, if possible."""
    try:
        width, height = data.get("resolution") or (0, 0)
        resolution = int(width), int(height)
    except (TypeError, ValueError):
        resolution = 0, 0
    message = f"missing {error}" if isinstance(error, KeyError) else str(error)
    return Camera(str(data.get("source", "0")), resolution, extra=dict(data), error=message)


def _camera_to_dict(camera: Camera, name: str) -> dict:
    """The data written in the file for a camera called `name`."""
    if camera.error is not None:
        renamed = {"camera_name": name} if "camera_name" in camera.extra else {}
        return {**camera.extra, **renamed}
    data = {**camera.extra, "source": camera.source, "resolution": list(camera.resolution)}
    intrinsics = camera.intrinsics
    if intrinsics is not None:
        data.update({
            "image_width": intrinsics.image_size[0],
            "image_height": intrinsics.image_size[1],
            "camera_name": name,
            "camera_matrix": _matrix(intrinsics.K, 3, 3),
            "distortion_model": str(intrinsics.model),
            "distortion_coefficients": _matrix(
                intrinsics.distortion_coefficients, 1, intrinsics.distortion_coefficients.size)})
        if camera.rectification is not None:
            data["rectification_matrix"] = _matrix(camera.rectification, 3, 3)
        if camera.projection is not None:
            data["projection_matrix"] = _matrix(camera.projection, 3, 4)
        if camera._intrinsics_rms is not None:
            data["rms"] = intrinsics.rms
        if camera.calibrated_at is not None:
            data["calibrated_at"] = camera.calibrated_at
        if camera.calibrated_source is not None:
            data["calibrated_source"] = camera.calibrated_source
    if camera.extrinsics is not None:
        data["extrinsics"] = _extrinsics_to_dict(camera.extrinsics)
    return data


class RigStore:
    """The cameras of the rig, the source of truth for the application.

    The camera file is read once, on first use, and rewritten on every change:
    nothing else is expected to modify it while the application runs.
    """

    def __init__(self, path: Path | None = None):
        self.path = path or data_folder() / "cameras.yaml"
        self._cameras: dict[str, Camera] | None = None  # None until the file has been read
        self._header: dict = {}  # the rest of the file, unknown keys included

    @property
    def cameras(self) -> Mapping[str, Camera]:
        """The cameras by name, read-only; none if the file does not exist.

        ValueError if the file cannot be parsed.
        """
        if self._cameras is None:
            self._header, self._cameras = self._read()
        return MappingProxyType(self._cameras)

    def put(self, name: str, camera: Camera, old: str | None = None):
        """Adds or updates a camera; with `old` renames it, keeping its position."""
        cameras = dict(self.cameras)
        previous = cameras.get(name if old is None else old)
        if previous is not None:
            camera = camera._replacing(previous)
        if old is not None and old != name:
            if name in cameras:
                raise ValueError(tr("Camera “{name}” already exists").format(name=name))
            cameras = {name if k == old else k: c for k, c in cameras.items()}
        cameras[name] = camera
        self._save(cameras)

    def put_extrinsics(self, extrinsics: Mapping[str, Extrinsics]):
        """Replaces the poses of the whole rig, by camera name.

        The cameras left out lose theirs: it would refer to a different frame.
        """
        self._save({name: camera.with_extrinsics(extrinsics.get(name))
                    for name, camera in self.cameras.items()})

    def remove(self, name: str):
        """Removes a camera; does nothing if it is not there."""
        cameras = dict(self.cameras)
        if cameras.pop(name, None) is not None:
            self._save(cameras)

    def export(self, path: Path):
        """Writes a copy of the camera file."""
        write_yaml(path, self._document(self.cameras))

    def _save(self, cameras: dict[str, Camera]):
        """Writes the file; the cameras in memory change only if this succeeds."""
        write_yaml(self.path, self._document(cameras))
        self._cameras = cameras

    def _document(self, cameras: Mapping[str, Camera]) -> dict:
        entries = {name: _camera_to_dict(c, name) for name, c in cameras.items()}
        return {**self._header, "cameras": entries}

    def _read(self) -> tuple[dict, dict[str, Camera]]:
        """The content of the file: everything but the cameras, and the cameras."""
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {"version": VERSION}, {}
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise ValueError(
                tr("{path} is not valid YAML:\n{error}").format(path=self.path, error=exc)) from exc
        if data is None:
            data = {"version": VERSION}
        cameras = data.get("cameras", {}) if isinstance(data, dict) else None
        if not isinstance(cameras, dict) or data.get("version") != VERSION \
                or not all(isinstance(c, dict) for c in cameras.values()):
            raise ValueError(tr("{path} is not a camera file (version {version})").format(
                path=self.path, version=VERSION))
        parsed = {}
        for name, entry in cameras.items():
            try:
                parsed[str(name)] = _camera_from_dict(entry)
            except (KeyError, TypeError, ValueError) as exc:
                parsed[str(name)] = _invalid_camera(entry, exc)
        return data, parsed
