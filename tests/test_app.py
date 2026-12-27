"""Application: the whole flow in the real window, from a video to the saved calibration."""
import sys
from pathlib import Path

from tests import appflow

MAIN = Path(__file__).parent.parent / "main.py"


def test_full_flow(tmp_path, monkeypatch):
    """Starting from a video of the target, the window captures the samples, calibrates, saves to the camera file and recovers the simulated camera."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    appflow.check(appflow.self_test([sys.executable, str(MAIN)], tmp_path))
