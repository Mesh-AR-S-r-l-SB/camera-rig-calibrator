"""Target, calibration and interface choices, remembered between runs.

Also where the user's files are and how they are written, shared with the camera file.
"""
from __future__ import annotations

import os
from dataclasses import MISSING, dataclass, field, fields
from pathlib import Path

import yaml
from PySide6 import QtCore

from .models import ArucoDict, Language, Model, Pattern


def data_folder() -> Path:
    """The folder of the current user's files."""
    base = os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share"
    return Path(base) / "Mesh AR"


def write_yaml(path: Path, data: dict):
    """Writes the whole file, creating the folder if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(yaml.safe_dump(data, sort_keys=False, default_flow_style=None,
                                  allow_unicode=True), encoding="utf-8")
    os.replace(tmp, path)  # atomic: the file is never left half-written


def _default_path() -> Path:
    return data_folder() / "calibrator.yaml"


def _read(path: Path) -> dict:
    """A missing or corrupt file means no settings."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def _system_language() -> Language:
    """Italian on an Italian system, English on any other."""
    italian = QtCore.QLocale.system().uiLanguages()[0].startswith("it")
    return Language.IT if italian else Language.EN


@dataclass
class Settings:
    """The remembered choices, with their defaults, and the file they are saved in."""
    pattern: Pattern = Pattern.CHESSBOARD
    cols: int = 9
    rows: int = 6
    square_mm: float = 19.0
    marker_mm: float = 14.0
    dictionary: ArucoDict = ArucoDict.DICT_5X5_250
    model: Model = Model.RATIONAL_POLYNOMIAL
    max_speed_px: float = 4.0
    accept_all: bool = False
    reject_outliers: bool = True
    language: Language = field(default_factory=_system_language)
    path: Path = field(default_factory=_default_path, compare=False)  # not saved

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        """Missing and invalid values are replaced by the defaults."""
        settings = cls(path=path or _default_path())
        data = _read(settings.path)
        for name, default in _defaults().items():
            value = data.get(name)
            if value is None:
                continue
            try:
                setattr(settings, name, _convert(name, value))
            except (TypeError, ValueError, OverflowError):
                pass  # invalid value: keep the default
        return settings

    def update(self, **values):
        """Changes and saves the given settings; the others are kept as they are in the file."""
        unknown = values.keys() - _defaults().keys()
        if unknown:
            raise TypeError(f"unknown settings: {', '.join(sorted(unknown))}")
        values = {name: _convert(name, value) for name, value in values.items()}
        for name, value in values.items():
            setattr(self, name, value)
        # YAML takes plain strings, not enum members.
        plain = {name: str(v) if isinstance(v, str) else v for name, v in values.items()}
        write_yaml(self.path, {**_read(self.path), **plain})


def _defaults() -> dict:
    """Name and default of every saved setting."""
    return {f.name: f.default if f.default_factory is MISSING else f.default_factory()
            for f in fields(Settings) if f.name != "path"}


def _convert(name: str, value):
    """`value` with the type of the setting; ValueError or TypeError if it cannot be."""
    default = _defaults()[name]
    return type(default)(value)
