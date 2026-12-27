"""Target di calibrazione: descrizione, rilevamento e generazione stampabile."""
from __future__ import annotations

import base64
from dataclasses import dataclass

import cv2
import numpy as np

PATTERNS = {
    "chessboard": "Scacchiera",
    "circles": "Cerchi (griglia simmetrica)",
    "acircles": "Cerchi asimmetrici",
    "charuco": "ChArUco",
}
ARUCO_DICTS = ["DICT_4X4_50", "DICT_4X4_250", "DICT_5X5_100", "DICT_5X5_250",
               "DICT_6X6_250", "DICT_APRILTAG_36h11"]


@dataclass(frozen=True)
class Board:
    """cols/rows: angoli interni (scacchiera) o cerchi; quadrati per ChArUco.

    square: lato del quadrato / interasse dei cerchi in metri.
    """
    pattern: str = "chessboard"
    cols: int = 9
    rows: int = 6
    square: float = 0.025
    marker: float = 0.018
    dictionary: str = "DICT_5X5_250"

    def __post_init__(self):
        if self.pattern not in PATTERNS:
            raise ValueError(f"Pattern sconosciuto: {self.pattern}")
        if self.cols < 3 or self.rows < 3:
            raise ValueError("Servono almeno 3 colonne e 3 righe")
        if self.square <= 0:
            raise ValueError("Il lato del quadrato deve essere positivo")
        if self.pattern == "charuco" and not 0 < self.marker < self.square:
            raise ValueError("Il marker deve essere più piccolo del quadrato")

    def object_points(self) -> np.ndarray:
        """Punti 3D (N,3) del target nel suo sistema di riferimento (z=0)."""
        if self.pattern == "charuco":
            return np.asarray(self.cv_charuco().getChessboardCorners(), np.float32)
        pts = np.zeros((self.rows * self.cols, 3), np.float32)
        for r in range(self.rows):
            for c in range(self.cols):
                if self.pattern == "acircles":
                    pts[r * self.cols + c] = ((2 * c + r % 2) * self.square, r * self.square, 0)
                else:
                    pts[r * self.cols + c] = (c * self.square, r * self.square, 0)
        return pts

    def cv_charuco(self):
        dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, self.dictionary))
        if (self.cols * self.rows) // 2 > len(dictionary.bytesList):
            raise ValueError(f"{self.dictionary} non ha abbastanza marker per questa board")
        return cv2.aruco.CharucoBoard((self.cols, self.rows), self.square,
                                      self.marker, dictionary)


@dataclass
class Detection:
    corners: np.ndarray  # (N,1,2) float32, pixel
    ids: np.ndarray      # (N,) indici in Board.object_points()


class Detector:
    MIN_CHARUCO = 8

    def __init__(self, board: Board):
        self.board = board
        self._charuco = (cv2.aruco.CharucoDetector(board.cv_charuco())
                         if board.pattern == "charuco" else None)

    def detect(self, gray: np.ndarray) -> Detection | None:
        if self.board.pattern == "chessboard":
            return self._chessboard(gray)
        if self.board.pattern == "charuco":
            return self._detect_charuco(gray)
        return self._circles(gray)

    def _all_ids(self) -> np.ndarray:
        return np.arange(self.board.cols * self.board.rows)

    def _chessboard(self, gray):
        size = (self.board.cols, self.board.rows)
        # Ricerca su immagine ridotta per restare fluidi, rifinitura a piena risoluzione.
        scale = max(1.0, np.sqrt(gray.size / (640 * 480)))
        small = gray if scale == 1.0 else cv2.resize(
            gray, None, fx=1 / scale, fy=1 / scale, interpolation=cv2.INTER_AREA)
        # Senza CALIB_CB_FAST_CHECK: scarta scacchiere buone con poca luce o dominanti di colore.
        flags = cv2.CALIB_CB_ADAPTIVE_THRESH | cv2.CALIB_CB_NORMALIZE_IMAGE
        found, corners = cv2.findChessboardCorners(small, size, flags=flags)
        if not found:
            return None
        corners = (corners + 0.5) * np.float32([gray.shape[1] / small.shape[1],
                                                 gray.shape[0] / small.shape[0]]) - 0.5
        # La finestra di rifinitura non deve includere l'angolo adiacente.
        grid = corners.reshape(self.board.rows, self.board.cols, 2)
        spacing = min(np.linalg.norm(np.diff(grid, axis=0), axis=2).min(),
                      np.linalg.norm(np.diff(grid, axis=1), axis=2).min())
        win = int(np.clip(spacing / 2 - 1, 2, 11))
        cv2.cornerSubPix(gray, corners, (win, win), (-1, -1),
                         (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER, 40, 0.001))
        return Detection(corners.astype(np.float32), self._all_ids())

    def _circles(self, gray):
        flags = (cv2.CALIB_CB_ASYMMETRIC_GRID if self.board.pattern == "acircles"
                 else cv2.CALIB_CB_SYMMETRIC_GRID)
        params = cv2.SimpleBlobDetector_Params()
        params.maxArea = gray.size / 20
        found, centers = cv2.findCirclesGrid(
            gray, (self.board.cols, self.board.rows), flags=flags,
            blobDetector=cv2.SimpleBlobDetector_create(params))
        if not found:
            return None
        return Detection(centers.astype(np.float32), self._all_ids())

    def _detect_charuco(self, gray):
        corners, ids, _, _ = self._charuco.detectBoard(gray)
        if ids is None or len(ids) < self.MIN_CHARUCO:
            return None
        ids = ids.ravel()
        # Punti (quasi) allineati rendono degenere la stima della posa.
        xy = self.board.object_points()[ids, :2]
        if np.linalg.matrix_rank(xy - xy.mean(axis=0), tol=self.board.square / 2) < 2:
            return None
        return Detection(corners.astype(np.float32), ids)


def board_svg(board: Board) -> str:
    """SVG in millimetri reali: stampare al 100% (nessun 'adatta alla pagina')."""
    s = board.square * 1000.0
    margin = s
    body: list[str] = []
    if board.pattern == "chessboard":
        w, h = (board.cols + 1) * s, (board.rows + 1) * s
        for r in range(board.rows + 1):
            for c in range(board.cols + 1):
                if (r + c) % 2 == 0:
                    body.append(f'<rect x="{margin + c * s}" y="{margin + r * s}" '
                                f'width="{s}" height="{s}"/>')
    elif board.pattern == "charuco":
        w, h = board.cols * s, board.rows * s
        px = 200
        img = board.cv_charuco().generateImage((board.cols * px, board.rows * px))
        data = base64.b64encode(cv2.imencode(".png", img)[1].tobytes()).decode()
        body.append(f'<image x="{margin}" y="{margin}" width="{w}" height="{h}" '
                    f'style="image-rendering:pixelated" href="data:image/png;base64,{data}"/>')
    else:
        pts = board.object_points()[:, :2] * 1000.0
        radius = s * 0.3
        w, h = pts[:, 0].max() + 2 * radius, pts[:, 1].max() + 2 * radius
        for x, y in pts:
            body.append(f'<circle cx="{margin + radius + x}" cy="{margin + radius + y}" '
                        f'r="{radius}"/>')
    tw, th = w + 2 * margin, h + 2 * margin
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{tw}mm" height="{th}mm" '
            f'viewBox="0 0 {tw} {th}">\n<rect width="{tw}" height="{th}" fill="white"/>\n'
            + "\n".join(body) + "\n</svg>\n")
