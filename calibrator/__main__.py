"""Command line start: `camera-rig-calibrator`, `python -m calibrator` and main.py."""
from __future__ import annotations

import sys


def main() -> int:
    """Shows the application, or checks it with `--self-test report.json`."""
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
        from . import selftest
        return selftest.run(sys.argv[2])
    from .app import Application
    return Application().exec()


if __name__ == "__main__":
    sys.exit(main())
