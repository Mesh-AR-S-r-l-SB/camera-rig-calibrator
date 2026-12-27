"""Scene for the self-test of the application, run from source or from the executable.

A video shows a 9x6 chessboard seen by a known camera; the camera file has it as its only source.
"""
import json
import os
import subprocess
from pathlib import Path

import cv2
import numpy as np
import yaml

from calibrator.storage.rig import Camera, RigStore
from calibrator.storage.settings import Settings

SIZE = (640, 480)
K_TRUE = np.array([[550.0, 0, 320], [0, 550, 240], [0, 0, 1]])
SQUARE = 0.019  # metres, the default target


def write_video(path: Path, views: int = 60):
    side = 60  # pixels per square
    cells = np.indices((7, 10)).sum(axis=0) % 2
    sheet = cv2.copyMakeBorder(np.kron(cells * 255, np.ones((side, side))).astype(np.uint8),
                               side, side, side, side, cv2.BORDER_CONSTANT, value=255)
    h, w = sheet.shape
    # sheet pixels -> metres on the target plane
    to_metres = np.diag([SQUARE / side, SQUARE / side, 1.0])
    centre = np.array([w, h, 0]) / 2 * SQUARE / side
    corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]]).reshape(-1, 1, 2)

    video = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, SIZE)
    assert video.isOpened()
    rng = np.random.default_rng(0)
    written = 0
    while written < views:
        R = cv2.Rodrigues(rng.uniform([-0.7, -0.7, -0.4], [0.7, 0.7, 0.4]))[0]
        z = rng.uniform(0.25, 0.6)
        u, v = rng.uniform(0, SIZE[0]), rng.uniform(0, SIZE[1])
        t = z * np.linalg.solve(K_TRUE, [u, v, 1.0]) - R @ centre
        H = K_TRUE @ np.column_stack([R[:, 0], R[:, 1], t]) @ to_metres
        seen = cv2.perspectiveTransform(corners, H).reshape(-1, 2)
        if (seen < 2).any() or (seen > np.array(SIZE) - 2).any():
            continue
        frame = cv2.warpPerspective(sheet, H, SIZE, flags=cv2.INTER_LINEAR, borderValue=90)
        video.write(cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR))
        written += 1
    video.release()


def self_test(command: list[str], folder: Path, timeout: float = 300) -> dict:
    """Runs `command --self-test` on a new configuration in `folder`; returns its report."""
    video, report = folder / "target.mp4", folder / "report.json"
    write_video(video)
    cameras = folder / "Mesh AR" / "cameras.yaml"
    RigStore(cameras).put("self-test", Camera(source=str(video)))
    # A video has no still moments: the movement filter must be off
    Settings(path=cameras.with_name("calibrator.yaml")).update(
        language="it", model="plumb_bob", max_speed_px=0.0)
    process = subprocess.Popen([*command, "--self-test", str(report)],
                               env={**os.environ, "LOCALAPPDATA": str(folder)})
    try:
        code = process.wait(timeout)
    finally:
        kill(process)
    assert report.exists(), f"no report, exit code {code}"
    result = json.loads(report.read_text(encoding="utf-8"))
    result["exit_code"] = code
    result["camera"] = yaml.safe_load(cameras.read_text(encoding="utf-8"))["cameras"]["self-test"]
    return result


def kill(process: subprocess.Popen):
    """Also kills the children: a one-file executable runs the app in a child process."""
    if process.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)],
                           capture_output=True)
        process.kill()
        process.wait()


def check(result: dict):
    """The run succeeded and the saved calibration recovers the simulated camera."""
    assert not result["errors"], "\n".join(result["errors"])
    assert result["exit_code"] == 0
    entry = result["camera"]
    K = np.array(entry["camera_matrix"]["data"]).reshape(3, 3)
    assert np.abs(K - K_TRUE).max() < 10, K
    assert entry["rms"] < 0.5
    assert (entry["image_width"], entry["image_height"]) == SIZE
