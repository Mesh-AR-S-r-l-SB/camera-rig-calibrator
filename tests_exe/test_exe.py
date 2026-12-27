"""The built executable (Windows). Run after PyInstaller:

    python -m pytest tests_exe

It tests dist/IntrinsicsCalibrator.exe, or the file named in the IC_EXE variable.
The window appears on screen for a few seconds.
"""
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

from tests import appflow

ROOT = Path(__file__).parent.parent
EXE = Path(os.environ.get("IC_EXE") or ROOT / "dist" / "IntrinsicsCalibrator.exe").resolve()

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the executable is for Windows")


@pytest.fixture(scope="module", autouse=True)
def built():
    assert EXE.is_file(), f"{EXE} not found: build it first"


@pytest.fixture(scope="module")
def bundle() -> list[str]:
    """Files packed in the executable, with forward slashes."""
    from PyInstaller.archive.readers import CArchiveReader
    return [name.replace("\\", "/") for name in CArchiveReader(str(EXE)).toc]


def test_full_flow(tmp_path):
    """The executable goes from a video of the target to the saved calibration, finds all its bundled files and reports no error."""
    result = appflow.self_test([str(EXE)], tmp_path)
    assert result["frozen"]
    appflow.check(result)


def test_normal_start(tmp_path):
    """Started as a user would, on an empty configuration, it is still running after 15 seconds."""
    process = subprocess.Popen([str(EXE)], env={**os.environ, "LOCALAPPDATA": str(tmp_path)})
    try:
        time.sleep(15)
        assert process.poll() is None, f"exited with code {process.returncode}"
    finally:
        appflow.kill(process)


def test_no_unwanted_libraries(bundle):
    """The Qt libraries the app does not use are left out, in particular the GPL-3.0 virtual keyboard."""
    unwanted = re.compile(r"virtualkeyboard|Qt6(Network|Pdf|Qml|Quick|WebEngine)", re.I)
    assert not [name for name in bundle if unwanted.search(name)]


def test_licences(bundle):
    """Every licence of the repository is both inside the executable and in licenses.zip next to it."""
    expected = {p.name for p in (ROOT / "licenses").iterdir()} | {
        "LICENSE", "NOTICE", "THIRD-PARTY-NOTICES.md", "VERSIONS.txt", "python-LICENSE.txt",
        "opencv-LICENSE.txt", "opencv-LICENSE-3RD-PARTY.txt", "numpy-LICENSE.txt",
        "pyyaml-LICENSE.txt"}
    with zipfile.ZipFile(EXE.parent / "licenses.zip") as archive:
        assert not expected - set(archive.namelist())
    assert not {f"licenses/{name}" for name in expected} - set(bundle)


def test_version_info():
    """The version shown in the file properties is the one in version_info.txt."""
    import pefile
    text = (ROOT / "version_info.txt").read_text(encoding="utf-8")
    expected = tuple(map(int, re.search(r"filevers=\(([\d, ]+)\)", text)[1].split(",")))
    pe = pefile.PE(str(EXE), fast_load=True)
    pe.parse_data_directories([pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
    info = pe.VS_FIXEDFILEINFO[0]
    ms, ls = info.FileVersionMS, info.FileVersionLS
    pe.close()
    assert (ms >> 16, ms & 0xFFFF, ls >> 16, ls & 0xFFFF) == expected
