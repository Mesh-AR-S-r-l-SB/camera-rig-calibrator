"""Threads that keep camera reading and calibration off the interface."""
from __future__ import annotations

import threading

import cv2
from PySide6 import QtCore

from ..i18n import tr
from ..vision.board import Board, Detector
from ..vision.sources import CameraSource


class CaptureWorker(QtCore.QThread):
    """Opens the camera, reads frames and looks for the target; waits for the GUI to finish."""
    frame_ready = QtCore.Signal(object, object, object)  # frame, detection, board
    ended = QtCore.Signal(str)

    def __init__(self, source: str, width: int, height: int, board: Board | None):
        super().__init__()
        self.args = (source, width, height)
        self.board = board  # the GUI may change it while capturing
        self._ack = threading.Event()
        self._stop = False

    def ack(self):
        self._ack.set()

    def stop(self):
        self._stop = True
        self._ack.set()

    def run(self):
        message = ""
        source = None
        try:
            source = CameraSource(*self.args)
            board = detector = None
            while not self._stop:
                frame = source.read()
                if frame is None:
                    message = tr("Camera not available")
                    break
                if self.board != board:
                    board = self.board
                    detector = Detector(board) if board else None
                det = detector.detect(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)) if detector else None
                self._ack.clear()
                self.frame_ready.emit(frame, det, board)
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

    done = QtCore.Signal(object)  # CalibrationResult
    failed = QtCore.Signal(str)

    def __init__(self, token, job):
        super().__init__()
        self.token = token  # tells which samples the result refers to
        self.job = job

    def run(self):
        try:
            self.done.emit(self.job())
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
