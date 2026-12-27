"""Parametri di target e calibrazione, ricordati tra un avvio e l'altro."""
from __future__ import annotations

from pathlib import Path

import yaml

from . import rig


def default_path() -> Path:
    return rig.default_path().with_name("calibrator.yaml")


def load(path: Path) -> dict:
    """Un file assente o rovinato equivale a nessuna impostazione."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def save(path: Path, data: dict):
    rig.save(path, data)
