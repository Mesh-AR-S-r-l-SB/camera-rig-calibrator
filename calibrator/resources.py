"""Identity of the application and location of the files shipped with it."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6 import QtGui

APP_NAME = "Intrinsics Calibrator"
ORG_NAME = "Mesh AR"
ORG_LEGAL = "Mesh AR S.r.l. SB"
ORG_SITE = "https://mesh-ar.dev"


def resource_path(name: str) -> str:
    """Path of a file in assets/, from source and in the executable."""
    base = getattr(sys, "_MEIPASS", None) or os.path.join(os.path.dirname(__file__), "..")
    return os.path.join(base, "assets", name)


def licenses_path() -> str:
    """In the exe, the folder with all licences; from source, the project root."""
    base = getattr(sys, "_MEIPASS", None)
    return os.path.join(base, "licenses") if base else os.path.dirname(os.path.dirname(__file__))


def license_files() -> list[Path]:
    """The notices on third-party components first, then every licence text."""
    base = Path(licenses_path())
    first = [base / name for name in ("THIRD-PARTY-NOTICES.md", "LICENSE", "NOTICE")]
    # From source the texts are in licenses/; the exe has them next to the three above
    folder = base if getattr(sys, "_MEIPASS", None) else base / "licenses"
    return first + sorted((p for p in folder.iterdir() if p.is_file() and p not in first),
                          key=lambda p: p.name.lower())


def app_icon() -> QtGui.QIcon:
    """Icon of the windows and of the taskbar."""
    return QtGui.QIcon(resource_path("icon.ico"))
