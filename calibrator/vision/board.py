"""Calibration target, and what is found of it in an image."""
from __future__ import annotations

import base64
from dataclasses import dataclass
from functools import cached_property

import cv2
import numpy as np

from ..i18n import tr
from ..models import ArucoDict, Pattern

MIN_CHARUCO = 8  # corners needed to trust a partial view


@dataclass(frozen=True)
class Board:
    """A calibration target: finds itself in images and draws itself for printing.

    cols/rows: inner corners (chessboard) or circles; squares for ChArUco.

    square: square side / circle spacing in metres.
    """
    pattern: Pattern = Pattern.CHESSBOARD
    cols: int = 9
    rows: int = 6
    square: float = 0.019
    marker: float = 0.014
    dictionary: ArucoDict = ArucoDict.DICT_5X5_250

    def __post_init__(self):
        if self.pattern not in set(Pattern):
            raise ValueError(tr("Unknown pattern: {pattern}").format(pattern=self.pattern))
        # Plain strings are accepted; the instance is frozen.
        object.__setattr__(self, "pattern", Pattern(self.pattern))
        object.__setattr__(self, "dictionary", ArucoDict(self.dictionary))
        if self.cols < 3 or self.rows < 3:
            raise ValueError(tr("At least 3 columns and 3 rows are needed"))
        if self.square <= 0:
            raise ValueError(tr("The square side must be positive"))
        if self.pattern == Pattern.CHARUCO and not 0 < self.marker < self.square:
            raise ValueError(tr("The marker must be smaller than the square"))
        if self.pattern == Pattern.CHARUCO:
            self.cv_charuco()  # the dictionary must have enough markers

    @property
    def has_orientation(self) -> bool:
        """False if the target looks the same after half a turn.

        Two cameras could then number its points from opposite corners.
        """
        if self.pattern == Pattern.CHESSBOARD:
            return (self.cols + self.rows) % 2 == 1
        if self.pattern == Pattern.ACIRCLES:
            return self.rows % 2 == 1
        return self.pattern == Pattern.CHARUCO

    def object_points(self) -> np.ndarray:
        """3D points (N,3) of the target in its own reference frame (z=0)."""
        if self.pattern == Pattern.CHARUCO:
            return np.asarray(self.cv_charuco().getChessboardCorners(), np.float32)
        pts = np.zeros((self.rows * self.cols, 3), np.float32)
        for r in range(self.rows):
            for c in range(self.cols):
                if self.pattern == Pattern.ACIRCLES:
                    pts[r * self.cols + c] = ((2 * c + r % 2) * self.square, r * self.square, 0)
                else:
                    pts[r * self.cols + c] = (c * self.square, r * self.square, 0)
        return pts

    def cv_charuco(self) -> cv2.aruco.CharucoBoard:
        """The ChArUco target for OpenCV; ValueError if the dictionary is too small."""
        dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, self.dictionary))
        if (self.cols * self.rows) // 2 > len(dictionary.bytesList):
            raise ValueError(tr("{dictionary} does not have enough markers for this board").format(
                dictionary=self.dictionary))
        return cv2.aruco.CharucoBoard((self.cols, self.rows), self.square,
                                      self.marker, dictionary)

    def detect(self, gray: np.ndarray) -> Detection | None:
        """The points of the target, None if it is not found."""
        if self.pattern == Pattern.CHESSBOARD:
            return self._chessboard(gray)
        if self.pattern == Pattern.CHARUCO:
            return self._charuco(gray)
        return self._circles(gray)

    @cached_property
    def _charuco_detector(self) -> cv2.aruco.CharucoDetector:
        return cv2.aruco.CharucoDetector(self.cv_charuco())

    def _all_ids(self) -> np.ndarray:
        return np.arange(self.cols * self.rows)

    def _chessboard(self, gray):
        size = (self.cols, self.rows)
        # Search on a downscaled image to stay responsive, refine at full resolution.
        scale = max(1.0, np.sqrt(gray.size / (640 * 480)))
        small = gray if scale == 1.0 else cv2.resize(
            gray, None, fx=1 / scale, fy=1 / scale, interpolation=cv2.INTER_AREA)
        # No CALIB_CB_FAST_CHECK: it rejects good chessboards in low light or with colour casts.
        flags = cv2.CALIB_CB_ADAPTIVE_THRESH | cv2.CALIB_CB_NORMALIZE_IMAGE
        found, corners = cv2.findChessboardCorners(small, size, flags=flags)
        if not found:
            return None
        corners = (corners + 0.5) * np.float32([gray.shape[1] / small.shape[1],
                                                 gray.shape[0] / small.shape[0]]) - 0.5
        # The refinement window must not include the neighbouring corner.
        grid = corners.reshape(self.rows, self.cols, 2)
        spacing = min(np.linalg.norm(np.diff(grid, axis=0), axis=2).min(),
                      np.linalg.norm(np.diff(grid, axis=1), axis=2).min())
        win = int(np.clip(spacing / 2 - 1, 2, 11))
        cv2.cornerSubPix(gray, corners, (win, win), (-1, -1),
                         (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER, 40, 0.001))
        return Detection(self, self._from_dark_corner(corners, gray), self._all_ids())

    def _from_dark_corner(self, corners: np.ndarray, gray: np.ndarray) -> np.ndarray:
        """The corners of a chessboard, starting from where the first inner square is dark.

        OpenCV starts from a different one according to how the target is turned in the image.
        """
        grid = corners.reshape(self.rows, self.cols, 2)
        along_row, along_col = grid[0, -1] - grid[0, 0], grid[-1, 0] - grid[0, 0]
        if along_row[0] * along_col[1] - along_row[1] * along_col[0] < 0:
            grid = grid[:, ::-1]  # numbered as if seen from behind
        centres = (grid[:-1, :-1] + grid[1:, :-1] + grid[:-1, 1:] + grid[1:, 1:]) / 4
        x, y = np.round(centres).astype(int).reshape(-1, 2).T
        values = gray[np.clip(y, 0, gray.shape[0] - 1), np.clip(x, 0, gray.shape[1] - 1)]
        dark = np.indices(centres.shape[:2]).sum(axis=0).ravel() % 2 == 0
        if values[dark].mean() > values[~dark].mean():
            grid = grid[::-1, ::-1]
        return grid.reshape(-1, 1, 2).astype(np.float32)

    def _circles(self, gray):
        flags = (cv2.CALIB_CB_ASYMMETRIC_GRID if self.pattern == Pattern.ACIRCLES
                 else cv2.CALIB_CB_SYMMETRIC_GRID)
        params = cv2.SimpleBlobDetector_Params()
        params.maxArea = gray.size / 20
        found, centers = cv2.findCirclesGrid(
            gray, (self.cols, self.rows), flags=flags,
            blobDetector=cv2.SimpleBlobDetector_create(params))
        if not found:
            return None
        return Detection(self, centers.astype(np.float32), self._all_ids())

    def _charuco(self, gray):
        corners, ids, _, _ = self._charuco_detector.detectBoard(gray)
        if ids is None or len(ids) < MIN_CHARUCO:
            return None
        ids = ids.ravel()
        # (Nearly) collinear points make pose estimation degenerate.
        xy = self.object_points()[ids, :2]
        if np.linalg.matrix_rank(xy - xy.mean(axis=0), tol=self.square / 2) < 2:
            return None
        return Detection(self, corners.astype(np.float32), ids)

    def svg(self) -> str:
        """Printable image, in true millimetres: print at 100% (no 'fit to page')."""
        s = self.square * 1000.0
        margin = s
        body: list[str] = []
        if self.pattern == Pattern.CHESSBOARD:
            w, h = (self.cols + 1) * s, (self.rows + 1) * s
            for r in range(self.rows + 1):
                for c in range(self.cols + 1):
                    if (r + c) % 2 == 0:
                        body.append(f'<rect x="{margin + c * s}" y="{margin + r * s}" '
                                    f'width="{s}" height="{s}"/>')
        elif self.pattern == Pattern.CHARUCO:
            w, h = self.cols * s, self.rows * s
            px = 200
            img = self.cv_charuco().generateImage((self.cols * px, self.rows * px))
            data = base64.b64encode(cv2.imencode(".png", img)[1].tobytes()).decode()
            body.append(f'<image x="{margin}" y="{margin}" width="{w}" height="{h}" '
                        f'style="image-rendering:pixelated" href="data:image/png;base64,{data}"/>')
        else:
            pts = self.object_points()[:, :2] * 1000.0
            radius = s * 0.3
            w, h = pts[:, 0].max() + 2 * radius, pts[:, 1].max() + 2 * radius
            for x, y in pts:
                body.append(f'<circle cx="{margin + radius + x}" cy="{margin + radius + y}" '
                            f'r="{radius}"/>')
        tw, th = w + 2 * margin, h + 2 * margin
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{tw}mm" height="{th}mm" '
                f'viewBox="0 0 {tw} {th}">\n<rect width="{tw}" height="{th}" fill="white"/>\n'
                + "\n".join(body) + "\n</svg>\n")


@dataclass(eq=False)
class Detection:
    """Points of a target found in an image."""

    board: Board
    corners: np.ndarray  # (N,1,2) float32, pixels
    ids: np.ndarray      # (N,) indices into board.object_points()

    def draw(self, image: np.ndarray):
        """Marks the points on the image."""
        size = self.board.cols, self.board.rows
        if self.board.pattern != Pattern.CHARUCO and len(self.ids) == size[0] * size[1]:
            cv2.drawChessboardCorners(image, size, self.corners, True)
        else:
            for x, y in self.corners.reshape(-1, 2):
                cv2.circle(image, (int(x), int(y)), 4, (0, 255, 255), -1, cv2.LINE_AA)
