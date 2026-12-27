# Intrinsics Calibrator

[![ci](https://github.com/Mesh-AR-S-r-l-SB/intrinsic-calibrator/actions/workflows/ci.yaml/badge.svg)](https://github.com/Mesh-AR-S-r-l-SB/intrinsic-calibrator/actions/workflows/ci.yaml)
[![release](https://img.shields.io/github/v/release/Mesh-AR-S-r-l-SB/intrinsic-calibrator)](https://github.com/Mesh-AR-S-r-l-SB/intrinsic-calibrator/releases)
[![license](https://img.shields.io/github/license/Mesh-AR-S-r-l-SB/intrinsic-calibrator)](LICENSE)
![python](https://img.shields.io/badge/python-3.11-blue)

Graphical tool (PySide6 + OpenCV) for camera intrinsic calibration, modelled on ROS `camera_calibration`.
The interface is available in English and Italian.

## Download

The Windows executable is attached to the [latest release](https://github.com/Mesh-AR-S-r-l-SB/intrinsic-calibrator/releases), with its SHA-256 and an archive of the licences. It is a single file and needs no installation.

## Running from source

Requires Python 3.11.

```
py -3.11 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
```

## Usage

The application starts maximised (F11 toggles full screen) on the list of **rig cameras**. Use *Add…* to enter a name, a source (camera index or RTSP/HTTP URL) and a resolution, then double-click a camera to open its intrinsic calibrator. The resolution is applied to local cameras only: a network stream keeps its own.

*Edit…*, *Remove* and *Export…* act on the list. *Calibrate* (extrinsics) is not available yet. *← Rig* goes back to the list.

The language follows the system (Italian or English) and can be changed with the flag selector at the top of the camera list.

### Calibrating a camera

1. **Target**: choose the type (chessboard, circles, asymmetric circles, ChArUco) and enter its real dimensions.
   For a chessboard you count the **inner corners** (a board of 10x7 squares = 9x6 corners).
   *SVG…*, next to *Type*, creates a true-scale SVG: print it at 100% and measure a side.
2. The camera opens by itself (*Retry* appears if it does not respond). Move the target until the 4 bars **X, Y, Size, Skew** are full (as in ROS).
   Samples are captured automatically, only when the target is still and its pose differs from the previous ones.
   Areas already covered turn green in the preview.
3. From the third sample on, every new one triggers a recalibration: the **Intrinsics** panel (RMS, linearity error, views used, matrix and distortion coefficients) and the rectified preview are updated. The alpha slider goes from 0 (crop) to 1 (keep every pixel).
   When you open a camera that is already calibrated, they show the saved calibration.
4. **SAVE** is enabled when the 4 bars reach 100% and writes the calibration into the rig camera, asking for confirmation if it already has one.

Distortion models: `plumb_bob` (5 coefficients), `rational_polynomial` (8 coefficients, default), `equidistant` (fisheye).

Under *Calibration > Advanced* you can set the maximum target movement between frames, accept every view (no diversity filter) and turn off the automatic rejection of outlier views.

*Target* and *Calibration* parameters are shared by all cameras and saved on every change in `%LOCALAPPDATA%\Mesh AR\calibrator.yaml`, together with the language. Changing the target resets the samples.

### Tips

- Always calibrate at the resolution you will use in production: intrinsics depend on it.
- An RMS below about 0.5 px is good. With fewer than ~15 varied views the result is unreliable.

## Camera file

All cameras, calibrated or not, are stored in `%LOCALAPPDATA%\Mesh AR\cameras.yaml` (`~/.local/share/Mesh AR/` where `LOCALAPPDATA` is not defined).
*Export…* saves a copy wherever you like.
A camera that has not been calibrated only has `source` and `resolution`.

```yaml
version: 1
cameras:
  left:                # camera name
    image_width: 1280
    image_height: 720
    # ... camera_matrix, distortion_*, rectification/projection_matrix as in ROS camera_info
    source: '0'
    resolution: [1280, 720]
    rms: 0.21
    calibrated_at: '2026-12-27T10:00:00+01:00'
```

If the source, resolution or calibration date of a camera changes, its `extrinsics` are dropped.

## Development

```
.venv\Scripts\pip install pytest
.venv\Scripts\python -m pytest tests
```

What each test checks, and its result: [tests/README.md](tests/README.md).

| File in `calibrator/` | Content |
|---|---|
| `core.py` | samples, calibration, saving |
| `board.py` | targets and detection |
| `sources.py` | cameras and network streams |
| `rig.py` | camera file |
| `settings.py` | saved parameters |
| `gui.py` | main window and calibration page |
| `rig_page.py` | camera list |
| `intrinsics_view.py` | intrinsics panel |
| `theme.py` | colours and logo |
| `i18n.py` | interface translations |

Interface strings are written in English and wrapped in `tr()`; add the Italian text to `i18n.py`. A test fails if one is missing.

## Executable and CI

Single-file executable (Windows):

```
.venv\Scripts\pip install pyinstaller
.venv\Scripts\python -m PyInstaller --clean --noconfirm IntrinsicsCalibrator.spec
```

The result is `dist\IntrinsicsCalibrator.exe`, plus `dist\licenses.zip`.

The workflows in `.github/workflows/` are read by both Forgejo and GitHub:
- `ci.yaml`: job `test` (pytest) and, if it passes, a Windows build with smoke test and artifact. On Forgejo, pushes to `main` also regenerate and commit `tests/README.md`.
- `release.yaml`: on `v*` tags it tests, builds and publishes the release; only the latest release is kept. On Forgejo it uses the `PACKAGE_TOKEN` secret (write:repository), falling back to the job token.

## Licence

Apache 2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE). Anyone redistributing the project or a derivative work must include the contents of `NOTICE`.

The libraries bundled in the executable keep their own licences: see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
