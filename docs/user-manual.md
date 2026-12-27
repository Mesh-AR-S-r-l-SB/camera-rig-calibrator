# Intrinsics Calibrator — user manual

Intrinsics Calibrator measures the intrinsic parameters of your cameras (focal length, principal point and lens distortion) from live images of a printed target. The result is saved in the ROS `camera_info` format.

- [Install and start](#install-and-start)
- [Prepare the target](#prepare-the-target)
- [The camera list](#the-camera-list)
- [Calibrate a camera](#calibrate-a-camera)
- [Judge the result](#judge-the-result)
- [Calibration options](#calibration-options)
- [Files](#files)
- [Troubleshooting](#troubleshooting)

## Install and start

On Windows, download `IntrinsicsCalibrator-<version>-windows-x64.exe` from the latest release and run it. It is a single file and needs no installation. The executable is not code-signed, so Windows SmartScreen may warn you: choose *More info*, then *Run anyway*.

To check the download, compare the output of this command with the `.sha256` file attached to the release:

```powershell
Get-FileHash .\IntrinsicsCalibrator-<version>-windows-x64.exe -Algorithm SHA256
```

To run from source instead, see the [README](../README.md#running-from-source).

The window starts maximised; **F11** toggles full screen. The interface is in English or Italian: it follows the system language, and the flag button above the camera list changes it. The **?** button shows information about the application; its **Licences** button shows the licences of the application and of the components it includes.

## Prepare the target

### Choose a type

| Type | What you enter in the two number fields | Whole target must be visible |
|---|---|---|
| Chessboard | **Inner corners**, horizontal × vertical. A board of 10×7 squares has 9×6 | Yes |
| Circles (symmetric grid) | Circles per row × number of rows | Yes |
| Asymmetric circles | Circles per row × number of rows | Yes |
| ChArUco | **Squares**, horizontal × vertical | No: 8 corners, not all on one line, are enough |

ChArUco is the easiest way to cover the edges of the image, because the target may be partly outside it.

### Enter the real dimensions

- **Chessboard**: the side of a square.
- **Circles**: the distance between the centres of two adjacent circles.
- **Asymmetric circles**: the vertical distance between two consecutive rows. It is half the distance between two adjacent circles of the same row.
- **ChArUco**: the side of a square, the side of a marker (smaller than the square) and the ArUco **dictionary** the board was made with.

The values must match the target you actually use.

### Print a target

*SVG…*, next to *Type*, creates a target with the current parameters, in true millimetres.

1. Print it at **100%** (actual size, not "fit to page").
2. Measure a square or a spacing with a ruler. If it differs from the value in the application, enter the measured one.
3. Fix the print to a flat, rigid support. A bent target gives a wrong calibration.

Check that the target fits the paper. The default chessboard (9×6 inner corners, 19 mm) with its white border is 228 × 171 mm and fits on A4.

## The camera list

The application opens on the list of rig cameras.

| Button | Action |
|---|---|
| *Add…* | Adds a camera |
| *Edit…* | Changes name, source or resolution of the selected camera |
| *Remove* | Deletes the selected camera **and its calibration**, after confirmation |
| *Export…* | Saves a copy of the whole camera file |
| *Calibrate* | Extrinsic calibration: not available yet |

A camera has:

- **Name**: unique in the list.
- **Source**: the index of a local camera (`0`, `1`, …) or the URL of an RTSP or HTTP stream.
- **Resolution**: requested from a local camera; `auto` leaves the choice to the camera. A network stream always keeps its own resolution.

A password written in a stream URL is stored as plain text in the camera file, and in every exported copy.

The **Status** column tells what is missing:

| Status | Meaning |
|---|---|
| To calibrate | The camera has no calibration |
| Intrinsics · *n* px | Calibrated, with that RMS error |
| Needs recalibration | The source or the resolution was changed after the calibration |

Renaming a camera keeps its calibration. If you change its **source** or resolution, the old calibration stays in the file but the camera is marked *Needs recalibration*; restoring the previous value makes it valid again.

## Calibrate a camera

Double-click a camera. It opens by itself; the live image is on the left and the controls are on the right.

1. **Set the target** in the *Target* panel. These settings are shared by all cameras.
2. **Choose the distortion model** (see [Calibration options](#calibration-options)). If unsure, keep the default.
3. **Show the target and move it.** Samples are captured automatically, when the target is still and its pose differs from the ones already taken. The status bar says what is happening:

   | Message | What to do |
   |---|---|
   | Target not detected | Bring the whole target into view; check type and dimensions |
   | Target detected - hold still | Stop moving for a moment |
   | Target detected - pose already captured, move or tilt it | Change position, distance or tilt |
   | Sample *n* captured | Move to the next pose |

4. **Fill the four bars:**

   | Bar | How to fill it |
   |---|---|
   | X | Move the target to the left and right edges of the image |
   | Y | Move it to the top and bottom edges |
   | Size | Bring it close, until it fills a good part of the image |
   | Skew | Tilt it with respect to the camera |

   The areas already covered turn green. Try to colour the corners of the image too: distortion is strongest there.
5. **Check the result** in the *Intrinsics* panel, which updates from the third sample on.
6. Press **SAVE**. It is enabled when all four bars are at 100% and there is a calibration of the current samples. If the camera already has a calibration, you are asked to confirm. The application then returns to the list.

*Reset* discards the samples and goes back to the saved calibration. *← Rig* returns to the list. Both *← Rig* and closing the window ask for confirmation if there are unsaved samples.

Changing the target also discards the samples.

## Judge the result

| Value | Meaning |
|---|---|
| RMS reprojection | How far, in pixels, the model is from the detected points. Green below 0.5, orange below 1, red from 1 up |
| Linearity error | How far rectified points are from a straight line, in pixels. Lower is better |
| Views used | Views used in the calculation, out of those collected |
| fx, fy | Focal lengths, in pixels |
| cx, cy | Principal point, in pixels; usually near the centre of the image |
| k*, p* | Radial and tangential distortion coefficients |

A low RMS alone is not enough: with fewer than about 15 varied views, or with views only in the centre, the result is unreliable.

*Rectified preview* shows the image with the distortion removed: straight edges in the scene must look straight, up to the borders. The *Scale (alpha)* slider goes from 0 (crop to valid pixels) to 1 (keep every pixel).

The value of the slider **at the moment you press SAVE** sets the `projection_matrix` written in the file. It does not change the camera matrix or the distortion coefficients.

When you open a calibrated camera, the panel and the preview show the saved calibration, without linearity error and number of views. If the source was changed after the calibration, the saved one is not shown.

## Calibration options

### Distortion model

| Model | Coefficients | Use it for |
|---|---|---|
| Pinhole - 5 coefficients (`plumb_bob`) | 5 | Ordinary lenses with little distortion |
| Pinhole - 8 coefficients (`rational_polynomial`), default | 8 | Wide-angle lenses, general use |
| Fisheye (`equidistant`) | 4 | Fisheye lenses |

Changing the model recalculates the calibration from the samples already collected.

Check that the software which will read the file supports the model you chose.

### Advanced

| Option | Default | Effect |
|---|---|---|
| Max movement | 4 px | Largest movement of the target between two frames for a sample to be taken. It avoids blurred samples; 0 turns the check off |
| Accept every view (no diversity filter) | Off | Takes samples even if similar to previous ones |
| Automatically reject outlier views | On | Leaves out views much worse than the others, as long as at least 8 remain |

## Files

| File | Content |
|---|---|
| `cameras.yaml` | The cameras and their calibrations |
| `calibrator.yaml` | Target and calibration settings, language |

Both are in `%LOCALAPPDATA%\Mesh AR\`, or in `~/.local/share/Mesh AR/` where `LOCALAPPDATA` is not defined.

```yaml
version: 1
cameras:
  left:                      # camera name
    image_width: 1280
    image_height: 720
    camera_name: left
    camera_matrix: {rows: 3, cols: 3, data: [...]}
    distortion_model: rational_polynomial
    distortion_coefficients: {rows: 1, cols: 8, data: [...]}
    rectification_matrix: {rows: 3, cols: 3, data: [...]}
    projection_matrix: {rows: 3, cols: 4, data: [...]}
    source: '0'
    resolution: [1280, 720]
    rms: 0.21
    calibrated_at: '2026-12-27T10:00:00+01:00'
```

A camera that has not been calibrated only has `source` and `resolution`. If the source is changed after a calibration, `calibrated_source` records the one it was made on: do not use that calibration for the new source. The calibration is valid **only at the resolution it was made at**, so calibrate at the resolution you will use.

*Export…* saves all cameras, in this same format.

## Troubleshooting

| Problem | Things to try |
|---|---|
| *Cannot open source* or *Camera not available* | Check the index or URL, close other programs using the camera, then press *Retry* |
| The target is never detected | Check the type; for a chessboard enter inner corners, not squares; keep the whole target in view, with its white border; avoid reflections |
| "Hold still" never goes away | Hold the target more steadily or rest it on a support; raise *Max movement* |
| The bars do not reach 100% | See the table in [Calibrate a camera](#calibrate-a-camera) |
| *More varied views are needed to calibrate* | Add views with different tilts and distances |
| High RMS | Check that the target is flat and the dimensions are right; avoid motion blur and poor light; *Reset* and repeat |
| *Resolution changed … reset the samples* | The camera changed resolution during the session: press *Reset* |
| *Cannot read the camera file* | `cameras.yaml` is damaged or in another format: fix it or move it elsewhere |
