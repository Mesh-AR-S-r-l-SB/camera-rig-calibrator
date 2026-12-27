"""Project: consistency of the files that describe it."""
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_same_version_everywhere():
    """The version in pyproject.toml is the one of the executable, in version_info.txt."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    info = (ROOT / "version_info.txt").read_text(encoding="utf-8")
    assert re.search(r"'ProductVersion', '([\d.]+)'", info)[1] == project["version"] + ".0"
