"""Where the user's files are, and how they are written."""
from __future__ import annotations

import os
from pathlib import Path

import yaml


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
