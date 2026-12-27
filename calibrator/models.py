"""Data models shared by the whole application."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import StrEnum

import cv2
import numpy as np


class LabeledEnum(StrEnum):
    """A string value with the English name shown in the interface."""

    label: str

    def __new__(cls, value: str, label: str):
        member = str.__new__(cls, value)
        member._value_ = value
        member.label = label
        return member


class Language(LabeledEnum):
    """Interface languages; the label is in the language itself."""
    EN = "en", "English"
    IT = "it", "Italiano"


class Pattern(LabeledEnum):
    """Kinds of calibration target."""
    CHESSBOARD = "chessboard", "Chessboard"
    CIRCLES = "circles", "Circles (symmetric grid)"
    ACIRCLES = "acircles", "Asymmetric circles"
    CHARUCO = "charuco", "ChArUco"


class ArucoDict(StrEnum):
    """Marker sets of a ChArUco target; the values are the names in cv2.aruco."""
    DICT_4X4_50 = "DICT_4X4_50"
    DICT_4X4_250 = "DICT_4X4_250"
    DICT_5X5_100 = "DICT_5X5_100"
    DICT_5X5_250 = "DICT_5X5_250"
    DICT_6X6_250 = "DICT_6X6_250"
    DICT_APRILTAG_36H11 = "DICT_APRILTAG_36h11"


class Model(LabeledEnum):
    """Distortion models, with the ROS names."""
    PLUMB_BOB = "plumb_bob", "Pinhole - 5 coefficients (plumb_bob)"
    RATIONAL_POLYNOMIAL = "rational_polynomial", "Pinhole - 8 coefficients (rational)"
    EQUIDISTANT = "equidistant", "Fisheye (equidistant)"


@dataclass(frozen=True, eq=False)
class Intrinsics:
    """Calibration of a camera, able to remove its distortion.

    `alpha` goes from 0 (rectified image without empty areas) to 1 (no pixel lost).
    """

    model: Model
    image_size: tuple[int, int]
    K: np.ndarray
    distortion_coefficients: np.ndarray
    rms: float | None               # reprojection error, None if not known
    # How a calibration just made went; not stored
    linear_error: float = math.nan  # mean over the views used, after rectification
    views: int = 0                  # how many it was given
    rejected: tuple[int, ...] = ()  # indices of the ones it dropped

    @property
    def is_fisheye(self) -> bool:
        return self.model == Model.EQUIDISTANT

    def new_camera_matrix(self, alpha: float = 0.0) -> np.ndarray:
        """Camera matrix of the rectified image."""
        if self.is_fisheye:
            return cv2.fisheye.estimateNewCameraMatrixForUndistortRectify(
                self.K, self.distortion_coefficients, self.image_size, np.eye(3), balance=alpha)
        return cv2.getOptimalNewCameraMatrix(
            self.K, self.distortion_coefficients, self.image_size, alpha)[0]

    def rectify_maps(self, alpha: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
        """The two maps that cv2.remap needs to rectify an image."""
        init = (cv2.fisheye.initUndistortRectifyMap if self.is_fisheye
                else cv2.initUndistortRectifyMap)
        return init(self.K, self.distortion_coefficients, np.eye(3),
                    self.new_camera_matrix(alpha), self.image_size, cv2.CV_16SC2)

    def rectify_points(self, points: np.ndarray) -> np.ndarray:
        """Position (N,2) of some image points in the rectified image."""
        undistort = cv2.fisheye.undistortPoints if self.is_fisheye else cv2.undistortPoints
        return undistort(points.reshape(-1, 1, 2).astype(np.float64), self.K,
                         self.distortion_coefficients, R=np.eye(3),
                         P=self.new_camera_matrix()).reshape(-1, 2)


@dataclass(frozen=True, eq=False)
class Extrinsics:
    """Pose of a camera in the frame of the reference camera of the rig."""

    rms: float | None = None               # reprojection error, None if not known
    rotation: np.ndarray | None = None     # 3x3, from the camera to the reference
    translation: np.ndarray | None = None  # position of the camera, metres
    # How a calibration just made went; not stored
    views: int = 0                         # how many detections of the camera it was given
    rejected: int = 0                      # how many of them it dropped
    extra: dict = field(default_factory=dict)  # unknown keys of the file, rewritten as read
