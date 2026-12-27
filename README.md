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
.venv\Scripts\pip install -r requirements.txt -c constraints.txt
.venv\Scripts\python main.py
```

## Usage

**Full instructions: [user manual](docs/user-manual.md).**

1. *Add…* a camera: name, source (camera index or RTSP/HTTP URL) and resolution. Double-click it.
2. Set the *Target* type and its real dimensions (*SVG…* creates one to print).
3. Move the target until the 4 bars **X, Y, Size, Skew** are full; samples are captured automatically.
4. Check the result and press **SAVE**.

Cameras and calibrations are stored in `%LOCALAPPDATA%\Mesh AR\cameras.yaml`, in the ROS `camera_info` format.

## Development

```
.venv\Scripts\pip install pytest -c constraints.txt
.venv\Scripts\python -m pytest tests
```

What each test checks, and its result: [tests/README.md](tests/README.md).

The executable has its own tests, to run after building it:

```
.venv\Scripts\python -m pytest tests_exe
```

They run `dist\IntrinsicsCalibrator.exe` (or the file in `IC_EXE`) through the whole flow, from a video of the target to the saved calibration, using the hidden option `--self-test report.json` and a temporary configuration folder.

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
| `selftest.py` | end-to-end check behind `--self-test` |

Interface strings are written in English and wrapped in `tr()`; add the Italian text to `i18n.py`. A test fails if one is missing.

## Executable and CI

Single-file executable (Windows):

```
.venv\Scripts\pip install pyinstaller -c constraints.txt
.venv\Scripts\python -m PyInstaller --clean --noconfirm IntrinsicsCalibrator.spec
```

The result is `dist\IntrinsicsCalibrator.exe`, plus `dist\licenses.zip`.

The workflows in `.github/workflows/` work both on GitHub and on a self-hosted server:
- `ci.yaml`: job `test` (pytest) on pushes and pull requests; it does not build the executable. On the self-hosted server, pushes to `main` also regenerate and commit `tests/README.md`.
- `release.yaml`: on `v*` tags it tests, builds, tests the executable and publishes the release; only the latest release is kept. On the self-hosted server it uses the `PACKAGE_TOKEN` secret (write:repository), falling back to the job token.

## Licence

Apache 2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE). Anyone redistributing the project or a derivative work must include the contents of `NOTICE`.

The libraries bundled in the executable keep their own licences: see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
