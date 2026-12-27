"""Threads that keep camera reading and calibration off the interface."""
from __future__ import annotations

import threading
from collections.abc import Callable

from PySide6 import QtCore

from ..i18n import tr
from ..models import Intrinsics
from ..session import CalibrationSession


class CaptureWorker(QtCore.QThread):
    """Reads the camera of a session; waits for the GUI to finish with each image."""
    frame_ready = QtCore.Signal(object, object)  # image, detection or None
    ended = QtCore.Signal(str)

    def __init__(self, session: CalibrationSession):
        super().__init__()
        self._session = session
        self._ack = threading.Event()
        self._stop = False

    def ack(self):
        """The GUI is done with the last image."""
        self._ack.set()

    def stop(self):
        """Asks the thread to end, without waiting for it."""
        self._stop = True
        self._ack.set()

    def run(self):
        message = ""
        source = None
        try:
            source = self._session.open_source()
            while not self._stop:
                image = source.read()
                if image is None:
                    message = tr("Camera not available")
                    break
                det = self._session.detect(image)
                self._ack.clear()
                self.frame_ready.emit(image, det)
                while not self._ack.wait(0.05):
                    if self._stop:
                        break
        except Exception as exc:  # noqa: BLE001 - shown to the user
            message = tr("Error: {error}").format(error=exc)
        finally:
            if source:
                source.close()
        self.ended.emit(message)


class CalibrationThread(QtCore.QThread):
    """Runs one calibration job off the interface."""

    done = QtCore.Signal(object)  # Intrinsics
    failed = QtCore.Signal(str)

    def __init__(self, job: Callable[[], Intrinsics]):
        super().__init__()
        self.job = job

    def run(self):
        try:
            self.done.emit(self.job())
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
