"""Image source: webcam or network stream."""
from __future__ import annotations

import sys

import cv2
import numpy as np

from ..i18n import tr


class CameraSource:
    """A webcam (by index) or a network stream (by URL)."""

    def __init__(self, spec: str | int, width: int = 0, height: int = 0):
        if isinstance(spec, str) and not spec.isdigit():
            self.cap = cv2.VideoCapture(spec)  # RTSP/HTTP URL
        else:
            index = int(spec)
            self.cap = (cv2.VideoCapture(index, cv2.CAP_DSHOW) if hasattr(cv2, "CAP_DSHOW")
                        and sys.platform == "win32" else cv2.VideoCapture(index))
            if width and height:
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        if not self.cap.isOpened():
            raise OSError(tr("Cannot open source {source}").format(source=spec))

    def read(self) -> np.ndarray | None:
        """Next BGR frame, None if the camera does not respond."""
        ok, frame = self.cap.read()
        return frame if ok else None

    def close(self):
        self.cap.release()
