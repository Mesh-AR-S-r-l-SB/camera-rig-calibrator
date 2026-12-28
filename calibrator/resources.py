"""Identity of the application and location of the files shipped with it."""
from __future__ import annotations

import os
import sys
from importlib import metadata
from pathlib import Path

from PySide6 import QtGui

APP_NAME = "Camera Rig Calibrator"
ORG_NAME = "Mesh AR"
ORG_LEGAL = "Mesh AR S.r.l. SB"
ORG_SITE = "https://mesh-ar.dev"
DISTRIBUTION = "camera-rig-calibrator"  # name of the package in pyproject.toml


def resource_path(name: str) -> str:
    """Path of a file in assets/, from source, installed and in the executable."""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(__file__)
    return os.path.join(base, "assets", name)


def license_files() -> list[Path]:
    """The notices on third-party components first, then every licence text."""
    names = ("THIRD-PARTY-NOTICES.md", "LICENSE", "NOTICE")
    bundle = getattr(sys, "_MEIPASS", None)
    root = Path(bundle, "licenses") if bundle else Path(__file__).parent.parent
    if (root / names[0]).is_file():  # the executable or the sources
        first = [root / name for name in names]
        # From source the texts are in licenses/; the exe has them next to the three above
        texts = [p for p in (root if bundle else root / "licenses").iterdir() if p.is_file()]
    else:  # installed: they are all in the metadata of the package
        shipped = {Path(f.locate()) for f in metadata.files(DISTRIBUTION)
                   if f.parts[0].endswith(".dist-info") and "licenses" in f.parts[1:-1]}
        first = sorted((p for p in shipped if p.name in names), key=lambda p: names.index(p.name))
        texts = shipped
    return first + sorted((p for p in texts if p not in first), key=lambda p: p.name.lower())


def app_icon() -> QtGui.QIcon:
    """Icon of the windows and of the taskbar."""
    return QtGui.QIcon(resource_path("icon.ico"))
