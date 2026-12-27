"""Data models shared by the whole application."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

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
    """Calibration of a camera, as stored in the rig."""

    model: Model
    image_size: tuple[int, int]
    K: np.ndarray
    distortion_coefficients: np.ndarray
    rms: float | None               # reprojection error, None if not known

    @property
    def is_fisheye(self) -> bool:
        return self.model == Model.EQUIDISTANT
