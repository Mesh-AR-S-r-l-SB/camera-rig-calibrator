# Camera Rig Calibrator

[![ci](https://github.com/Mesh-AR-S-r-l-SB/camera-rig-calibrator/actions/workflows/ci.yaml/badge.svg)](https://github.com/Mesh-AR-S-r-l-SB/camera-rig-calibrator/actions/workflows/ci.yaml)
[![release](https://img.shields.io/github/v/release/Mesh-AR-S-r-l-SB/camera-rig-calibrator)](https://github.com/Mesh-AR-S-r-l-SB/camera-rig-calibrator/releases)
[![license](https://img.shields.io/github/license/Mesh-AR-S-r-l-SB/camera-rig-calibrator)](LICENSE)
![python](https://img.shields.io/badge/python-3.11-blue)

**Calibrate a camera, or a whole rig, by just moving a printed target in front of it.** The application tells you
what to do next, takes the pictures by itself and shows the result while you work.

- **No key to press for each picture.** Hold the target still and it is captured, so one person can do it alone.
- **You always know what to do.** Live messages say if the target is not seen, to hold still, to move or tilt it.
- **You always know how much is left.** Coverage bars and green areas for a camera; views collected for each camera of a rig.
- **No wasted pictures.** Moving targets and poses already taken are skipped, and bad views are left out of the result.
- **No scripts, no folders of images, no files to edit.** Cameras are added in the window, webcams or RTSP/HTTP streams.
- **No installation.** On Windows it is a single executable.
- **Target included.** Create it in the application and print it at true size.
- **Check the rig at a glance.** A 3D view shows where the cameras are.

## From zero to a calibrated rig

1. **Add** the cameras and **print** a target.
2. **Double-click** each camera and move the target until the four bars are full, then **SAVE**.
3. Press **Calibrate**, set the origin where you want it, and show the target to the cameras until each has 10 views, then **SAVE**.

The result is one file with all the cameras, in the ROS `camera_info` format. The application is modelled on ROS
`camera_calibration`, without needing ROS, and is available in English and Italian.

## Download

The Windows executable is attached to the [latest release](https://github.com/Mesh-AR-S-r-l-SB/camera-rig-calibrator/releases), with its SHA-256 and an archive of the licences. It is a single file and needs no installation.

## Running from source

Requires Python 3.11.

```
py -3.11 -m venv .venv
.venv\Scripts\pip install -e . -c constraints.txt
.venv\Scripts\python main.py
```

## Installing in another project

```
pip install "git+https://github.com/Mesh-AR-S-r-l-SB/camera-rig-calibrator@<tag>"
camera-rig-calibrator
```

`python -m calibrator` does the same. The package needs `opencv-contrib-python`: do not install another OpenCV package in the same environment.

## Usage

**Full instructions: [user manual](docs/user-manual.md).**

1. *Add…* a camera: name, source (camera index or RTSP/HTTP URL) and resolution. Double-click it.
2. Set the *Target* type and its real dimensions (*SVG…* creates one to print).
3. Move the target until the 4 bars **X, Y, Size, Skew** are full; samples are captured automatically.
4. Check the result and press **SAVE**.
5. With two or more calibrated cameras, *Calibrate* finds their poses: *Set origin* with the target where the world starts, then hold it still where several cameras see it, until each has 10 views, and press **SAVE**. *3D view* shows where the cameras are.

Cameras and calibrations are stored in `%LOCALAPPDATA%\Mesh AR\cameras.yaml`, in the ROS `camera_info` format.

## Development

```
.venv\Scripts\pip install -e ".[dev]" -c constraints.txt
.venv\Scripts\python -m pytest tests
```

What each test checks, and its result: [tests/README.md](tests/README.md).

The executable has its own tests, to run after building it:

```
.venv\Scripts\python -m pytest tests_exe
```

They run `dist\CameraRigCalibrator.exe` (or the file in `IC_EXE`) through the whole flow, from a video of the target to the saved calibration, using the hidden option `--self-test report.json` and a temporary configuration folder.

| In `calibrator/` | Content |
|---|---|
| `__main__.py` | command line start |
| `app.py` | start of the application and choice of the language |
| `ui/` | main window, rig page and its 3D view, calibration pages and their widgets |
| `session.py` | what the two calibrations share: cameras, target, samples and jobs |
| `intrinsics_session.py` | calibration of one camera, from the first frame to saving, without interface code |
| `extrinsics_session.py` | extrinsic calibration of the rig, from the shared views to saving, without interface code |
| `vision/` | targets and detection, image sources, intrinsic and extrinsic calibration |
| `storage/` | camera file, saved parameters, ROS `camera_info` format |
| `models.py` | data shared by all the parts: intrinsics, target patterns, distortion models |
| `resources.py` | application identity and bundled files |
| `i18n.py` | interface translations |
| `selftest.py` | end-to-end check behind `--self-test` |

Each part uses only the ones below it: see the [class diagrams](docs/classes/README.md).

Dependencies are declared in `pyproject.toml`; `constraints.txt` pins the versions used by CI and by releases.

Interface strings are written in English and wrapped in `tr()`; add the Italian text to `i18n.py`. A test fails if one is missing.

## Executable and CI

Single-file executable (Windows):

```
.venv\Scripts\pip install -e ".[build]" -c constraints.txt
.venv\Scripts\python -m PyInstaller --clean --noconfirm CameraRigCalibrator.spec
```

The result is `dist\CameraRigCalibrator.exe`, plus `dist\licenses.zip`.

The workflows in `.github/workflows/` work both on GitHub and on a self-hosted server:
- `ci.yaml`: job `test` (pytest) on pushes and pull requests; it does not build the executable. On the self-hosted server, pushes to `main` also regenerate and commit `tests/README.md`. On pushes to `main`, once the tests pass, job `wiki` rewrites the code documentation in the wiki from the docstrings, with `.github/wiki.py`, and, on the self-hosted server, job `diagrams` renders the class diagrams and commits the SVGs that differ; the wiki must have a first page, created once from the web interface.
- `release.yaml`: on `v*` tags it tests, builds, tests the executable and publishes the release; only the latest release is kept. On the self-hosted server it uses the `PACKAGE_TOKEN` secret (write:repository), falling back to the job token.

## Licence

Apache 2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE). Anyone redistributing the project or a derivative work must include the contents of `NOTICE`.

The libraries bundled in the executable keep their own licences: see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
