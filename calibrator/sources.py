"""Sorgenti di immagini: webcam, stream/video, cartella di immagini."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


def imread(path: Path) -> np.ndarray | None:
    # cv2.imread non gestisce percorsi non ASCII su Windows.
    try:
        return cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)
    except OSError:
        return None


class Source:
    live = False
    name = ""

    def read(self) -> np.ndarray | None:
        """Prossimo frame BGR, None a fine sorgente."""
        raise NotImplementedError

    def close(self):
        pass


class CameraSource(Source):
    live = True

    def __init__(self, spec: str | int, width: int = 0, height: int = 0):
        self.name = f"Camera {spec}"
        if isinstance(spec, str) and not spec.isdigit():
            self.cap = cv2.VideoCapture(spec)  # URL RTSP/HTTP
        else:
            index = int(spec)
            self.cap = (cv2.VideoCapture(index, cv2.CAP_DSHOW) if hasattr(cv2, "CAP_DSHOW")
                        and __import__("sys").platform == "win32" else cv2.VideoCapture(index))
            if width and height:
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        if not self.cap.isOpened():
            raise OSError(f"Impossibile aprire la sorgente {spec}")

    def read(self):
        ok, frame = self.cap.read()
        return frame if ok else None

    def close(self):
        self.cap.release()


class VideoSource(CameraSource):
    live = False

    def __init__(self, path: str, step: int = 5):
        self.name = Path(path).name
        self.step = max(1, step)
        self.cap = cv2.VideoCapture(path)
        if not self.cap.isOpened():
            raise OSError(f"Impossibile aprire il video {path}")

    def read(self):
        for _ in range(self.step - 1):
            if not self.cap.grab():
                return None
        return super().read()


class FolderSource(Source):
    def __init__(self, folder: str):
        self.name = Path(folder).name
        self.files = sorted(p for p in Path(folder).iterdir()
                            if p.suffix.lower() in IMAGE_EXT)
        if not self.files:
            raise OSError("Nessuna immagine nella cartella")
        self.i = 0

    def read(self):
        while self.i < len(self.files):
            frame = imread(self.files[self.i])
            self.i += 1
            if frame is not None:
                return frame
        return None
