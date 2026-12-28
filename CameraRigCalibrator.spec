# -*- mode: python ; coding: utf-8 -*-
# Build: pyinstaller CameraRigCalibrator.spec
import os
import re
import shutil
import sys
from importlib import metadata

# Licence texts: bundled in the exe (About > Licences) and in dist/licenses.zip
LICENSES = os.path.join(workpath, "licenses")
shutil.rmtree(LICENSES, ignore_errors=True)
shutil.copytree("licenses", LICENSES)
for name in ("LICENSE", "NOTICE", "THIRD-PARTY-NOTICES.md"):
    shutil.copy(name, LICENSES)


def dist_file(dist, filename):
    found = [f for f in metadata.files(dist)
             if f.name == filename and ".dist-info" in f.parts[0]]
    return min(found, key=lambda f: len(f.parts)).locate()


for dist, filename, target in (
        ("opencv-contrib-python", "LICENSE.txt", "opencv-LICENSE.txt"),
        ("opencv-contrib-python", "LICENSE-3RD-PARTY.txt", "opencv-LICENSE-3RD-PARTY.txt"),
        ("numpy", "LICENSE.txt", "numpy-LICENSE.txt"),
        ("PyYAML", "LICENSE", "pyyaml-LICENSE.txt")):
    shutil.copy(dist_file(dist, filename), os.path.join(LICENSES, target))
shutil.copy(os.path.join(sys.base_prefix, "LICENSE.txt"),
            os.path.join(LICENSES, "python-LICENSE.txt"))
with open(os.path.join(LICENSES, "VERSIONS.txt"), "w", encoding="utf-8") as f:
    f.write(f"Python {sys.version.split()[0]}\n")
    for dist in ("PySide6", "shiboken6", "opencv-contrib-python", "numpy", "PyYAML", "pyinstaller"):
        f.write(f"{dist} {metadata.version(dist)}\n")
shutil.make_archive(os.path.join(DISTPATH, "licenses"), "zip", LICENSES)

EXCLUDES = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtQml", "PySide6.QtQuick",
    "PySide6.QtQuickWidgets", "PySide6.QtNetwork", "PySide6.QtSql", "PySide6.QtTest",
    "PySide6.QtMultimedia", "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "tkinter", "matplotlib", "scipy", "pandas", "IPython", "pytest",
]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=[("calibrator/assets/logo.png", "assets"), ("calibrator/assets/icon.ico", "assets"),
           ("calibrator/assets/mesh-ar.svg", "assets"), (LICENSES, "licenses")],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)
# The PySide6 hooks add DLLs the app does not use, even when the modules are excluded.
# Qt Virtual Keyboard in particular is GPL-3.0: it must not end up in the exe.
UNUSED_QT = re.compile(r"(Qt6(Network|Pdf|Qml|Quick|VirtualKeyboard)\w*|qtvirtualkeyboardplugin"
                       r"|qpdf|qtuiotouchplugin)\.dll$|[\\/](networkinformation|tls)[\\/]", re.I)
a.binaries = [b for b in a.binaries if not UNUSED_QT.search(b[0])]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="CameraRigCalibrator",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    icon="calibrator/assets/icon.ico",
    version="version_info.txt",
)
