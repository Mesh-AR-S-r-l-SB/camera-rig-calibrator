"""Graphical interface (PySide6) for intrinsic calibration."""
from __future__ import annotations

import os
import sys
import threading
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from . import core, i18n, rig, settings, theme
from .board import ARUCO_DICTS, PATTERNS, Board, Detection, Detector, board_svg
from .i18n import tr
from .intrinsics_view import IntrinsicsView
from .rig_page import RigPage
from .sources import CameraSource


class CaptureWorker(QtCore.QThread):
    """Opens the camera, reads frames and looks for the target; waits for the GUI to finish."""
    frame_ready = QtCore.Signal(object, object, object)  # frame, detection, board
    ended = QtCore.Signal(str)

    def __init__(self, source: str, width: int, height: int, board: Board | None):
        super().__init__()
        self.args = (source, width, height)
        self.board = board  # the GUI may change it while capturing
        self._ack = threading.Event()
        self._stop = False

    def ack(self):
        self._ack.set()

    def stop(self):
        self._stop = True
        self._ack.set()

    def run(self):
        message = ""
        source = None
        try:
            source = CameraSource(*self.args)
            board = detector = None
            while not self._stop:
                frame = source.read()
                if frame is None:
                    message = tr("Camera not available")
                    break
                if self.board != board:
                    board = self.board
                    detector = Detector(board) if board else None
                det = detector.detect(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)) if detector else None
                self._ack.clear()
                self.frame_ready.emit(frame, det, board)
                while not self._ack.wait(0.05):
                    if self._stop:
                        break
        except Exception as exc:  # noqa: BLE001 - shown to the user
            message = tr("Error: {error}").format(error=exc)
        finally:
            if source:
                source.close()
        self.ended.emit(message)


class CalibrationThread(QtCore.QThread):
    done = QtCore.Signal(object, float)
    failed = QtCore.Signal(str)

    def __init__(self, generation, board, samples, size, model, reject):
        super().__init__()
        self.generation = generation  # results for samples since reset are discarded
        self.args = (board, samples, size, model, reject)

    def run(self):
        try:
            board, samples, size, model, reject = self.args
            calib = core.calibrate(board, samples, size, model, reject)
            errs = [e for s in (samples[k] for k in calib.used)
                    if (e := core.linear_error(board, s.detection, calib)) is not None]
            self.done.emit(calib, float(np.mean(errs)) if errs else float("nan"))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class VideoLabel(QtWidgets.QLabel):
    def __init__(self):
        super().__init__()
        self.setAlignment(QtCore.Qt.AlignCenter)
        self.setMinimumSize(480, 360)
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Ignored)
        self.setStyleSheet("background:#09090b;color:#9f9fa9;")
        self.clear_frame()

    def clear_frame(self, text: str | None = None):
        self._pix: QtGui.QPixmap | None = None
        self.setText(text or tr("Opening the camera…"))

    def show_bgr(self, bgr: np.ndarray):
        rgb = np.ascontiguousarray(bgr[:, :, ::-1])
        h, w = rgb.shape[:2]
        self._pix = QtGui.QPixmap.fromImage(
            QtGui.QImage(rgb.data, w, h, 3 * w, QtGui.QImage.Format_RGB888).copy())
        self._refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh()

    def _refresh(self):
        if self._pix:
            self.setPixmap(self._pix.scaled(self.size(), QtCore.Qt.KeepAspectRatio,
                                            QtCore.Qt.SmoothTransformation))


APP_NAME = "Intrinsics Calibrator"
ORG_NAME = "Mesh AR"
ORG_LEGAL = "Mesh AR S.r.l. SB"
ORG_SITE = "https://mesh-ar.dev"


def resource_path(name: str) -> str:
    base = getattr(sys, "_MEIPASS", None) or os.path.join(os.path.dirname(__file__), "..")
    return os.path.join(base, "assets", name)


def licenses_path() -> str:
    """In the exe, the folder with all licences; from source, the project root."""
    base = getattr(sys, "_MEIPASS", None)
    return os.path.join(base, "licenses") if base else os.path.dirname(os.path.dirname(__file__))


def license_files() -> list[Path]:
    """The notices on third-party components first, then every licence text."""
    base = Path(licenses_path())
    first = [base / name for name in ("THIRD-PARTY-NOTICES.md", "LICENSE", "NOTICE")]
    # From source the texts are in licenses/; the exe has them next to the three above
    folder = base if getattr(sys, "_MEIPASS", None) else base / "licenses"
    return first + sorted((p for p in folder.iterdir() if p.is_file() and p not in first),
                          key=lambda p: p.name.lower())


class LicensesDialog(QtWidgets.QDialog):
    """Licence files on the left, the selected one on the right."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Licences"))
        self.resize(1000, 640)
        self.files = license_files()
        self.list = QtWidgets.QListWidget()
        self.list.addItems([p.name for p in self.files])
        self.list.setFixedWidth(260)
        self.text = QtWidgets.QTextBrowser()
        self.text.setOpenExternalLinks(True)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.list)
        row.addWidget(self.text, 1)
        column = QtWidgets.QVBoxLayout(self)
        column.addLayout(row, 1)
        column.addWidget(buttons)
        self.list.currentRowChanged.connect(self._show)
        self.list.setCurrentRow(0)

    def _show(self, row: int):
        path = self.files[row]
        content = path.read_text(encoding="utf-8", errors="replace")
        if path.suffix == ".md":
            self.text.setFont(self.font())
            self.text.setMarkdown(content)
        else:  # licence texts are shown exactly as written
            self.text.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont))
            self.text.setPlainText(content)


def use_language(app: QtWidgets.QApplication, code: str):
    """Sets the language of the app and of Qt's own buttons (Yes, No, Cancel)."""
    i18n.set_language(code)
    if getattr(app, "translator", None):
        app.removeTranslator(app.translator)
    app.translator = QtCore.QTranslator(app)
    folder = QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.TranslationsPath)
    if app.translator.load(f"qtbase_{i18n.language()}", folder):
        app.installTranslator(app.translator)


def preferred_language() -> str:
    """The saved choice, otherwise the system language."""
    stored = settings.load(settings.default_path()).get("language")
    if stored in i18n.LANGUAGES:
        return stored
    return "it" if QtCore.QLocale.system().uiLanguages()[0].startswith("it") else "en"


def app_icon() -> QtGui.QIcon:
    return QtGui.QIcon(resource_path("icon.ico"))


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Intrinsics Calibrator - Mesh AR")
        self.setWindowIcon(app_icon())
        self.db = core.SampleDB()
        self.board: Board | None = None
        self.worker: CaptureWorker | None = None
        self.calib_thread: CalibrationThread | None = None
        self.calib: core.Calibration | None = None
        self.maps = None
        self.coverage: np.ndarray | None = None
        self.prev_corners: np.ndarray | None = None
        self.camera = ""          # rig camera being calibrated
        self.entry: dict = {}     # its data in the rig file
        self.unsaved = False      # samples not yet saved to the rig
        self.from_file = False    # self.calib is the saved one, not from this session
        self.generation = 0       # changes when samples are reset
        self.stale = False        # some samples are not calibrated yet
        self.settings_path = settings.default_path()
        self._build_ui()
        self._load_settings()
        self._connect_settings()
        logo = theme.company_logo(resource_path("mesh-ar.svg"), 22)
        logo.setContentsMargins(0, 2, 8, 4)
        self.statusBar().addPermanentWidget(logo)
        self.resize(1250, 780)  # size after leaving full screen
        QtGui.QShortcut(QtGui.QKeySequence("F11"), self, self._toggle_fullscreen)
        self.rig_page.reload()

    def _change_language(self, code: str):
        """Saves the choice and rebuilds the window; only reachable from the rig page."""
        if code == i18n.language():
            return
        try:
            settings.save(self.settings_path,
                          {**settings.load(self.settings_path), "language": code})
        except OSError as exc:
            self.statusBar().showMessage(tr("Settings not saved: {error}").format(error=exc))
        app = QtWidgets.QApplication.instance()
        use_language(app, code)
        window = MainWindow()
        window.restoreGeometry(self.saveGeometry())
        window.show()
        app.window = window  # keeps it alive
        self.close()
        self.deleteLater()

    def _toggle_fullscreen(self):
        self.setWindowState(self.windowState() ^ QtCore.Qt.WindowFullScreen)

    def _about(self):
        """Centred column: the app on top, the company behind it below."""
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle(tr("About"))
        column = QtWidgets.QVBoxLayout(dialog)
        column.setContentsMargins(40, 28, 40, 20)
        column.setSpacing(0)
        column.setSizeConstraint(QtWidgets.QLayout.SetFixedSize)

        def add(widget, space: int = 0):
            column.addSpacing(space)
            column.addWidget(widget, 0, QtCore.Qt.AlignHCenter)

        def label(text: str, style: str = "") -> QtWidgets.QLabel:
            widget = QtWidgets.QLabel(text)
            widget.setAlignment(QtCore.Qt.AlignCenter)
            widget.setStyleSheet(style)
            return widget

        icon = QtWidgets.QLabel()
        ratio = self.devicePixelRatioF()
        pixmap = QtGui.QPixmap(resource_path("logo.png")).scaled(
            round(88 * ratio), round(88 * ratio),
            QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
        pixmap.setDevicePixelRatio(ratio)
        icon.setPixmap(pixmap)
        add(icon)
        add(label(APP_NAME, "font-size:20px;font-weight:bold;"), 8)

        line = QtWidgets.QFrame()
        line.setFixedSize(260, 1)
        line.setStyleSheet("background:palette(button);")
        add(line, 20)

        small = "font-size:11px;color:palette(mid);"
        add(label(tr("Developed by"), small), 18)
        add(theme.company_logo(resource_path("mesh-ar.svg"), 36), 8)
        add(label("Via Nino Dall'Oro 6, 26900 Lodi (LO)<br>"
                  f"{tr('VAT no.')} 14970200961", small), 12)
        link = label(f'<a href="{ORG_SITE}">mesh-ar.dev</a>')
        link.setOpenExternalLinks(True)
        add(link, 10)
        add(label(f"© 2026 {ORG_LEGAL}", small), 18)
        add(label(tr("Released under the Apache 2.0 licence"), small), 4)
        add(label(tr("Uses Qt and PySide6, OpenCV and FFmpeg"), small), 4)

        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok)
        buttons.setCenterButtons(True)
        buttons.accepted.connect(dialog.accept)
        licenses = buttons.addButton(tr("Licences"), QtWidgets.QDialogButtonBox.ActionRole)
        licenses.clicked.connect(lambda: LicensesDialog(dialog).exec())
        column.addSpacing(16)
        column.addWidget(buttons)
        dialog.exec()

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        self.video = VideoLabel()
        side = QtWidgets.QVBoxLayout()

        # Target
        tgt = QtWidgets.QGroupBox(tr("Target"))
        f = QtWidgets.QFormLayout(tgt)
        self.pattern = QtWidgets.QComboBox()
        for key, label in PATTERNS.items():
            self.pattern.addItem(tr(label), key)
        self.pattern.currentIndexChanged.connect(self._pattern_changed)
        self.cols = QtWidgets.QSpinBox(minimum=3, maximum=60, value=9)
        self.rows = QtWidgets.QSpinBox(minimum=3, maximum=60, value=6)
        self.square = QtWidgets.QDoubleSpinBox(decimals=2, minimum=0.1, maximum=2000,
                                               value=19.0, suffix=" mm")
        self.marker = QtWidgets.QDoubleSpinBox(decimals=2, minimum=0.1, maximum=2000,
                                               value=14.0, suffix=" mm")
        self.dict_combo = QtWidgets.QComboBox()
        self.dict_combo.addItems(ARUCO_DICTS)
        self.dict_combo.setCurrentText("DICT_5X5_250")
        gen = QtWidgets.QPushButton("SVG…")
        gen.setToolTip(tr("Generate a printable target (SVG)"))
        gen.clicked.connect(self._export_board)
        kind = QtWidgets.QHBoxLayout()
        kind.addWidget(self.pattern, 1)
        kind.addWidget(gen)
        grid = QtWidgets.QHBoxLayout()
        grid.addWidget(self.cols, 1)
        grid.addWidget(QtWidgets.QLabel("×"))
        grid.addWidget(self.rows, 1)
        sizes = QtWidgets.QHBoxLayout()
        sizes.addWidget(self.square, 1)
        sizes.addWidget(self.marker, 1)
        self.grid_label = QtWidgets.QLabel()
        self.size_label = QtWidgets.QLabel()
        self.dict_row = (QtWidgets.QLabel(tr("Dictionary")), self.dict_combo)
        f.addRow(tr("Type"), kind)
        f.addRow(self.grid_label, grid)
        f.addRow(self.size_label, sizes)
        f.addRow(*self.dict_row)
        side.addWidget(tgt)
        self._pattern_changed()

        # Options
        opt = QtWidgets.QGroupBox(tr("Calibration"))
        f = QtWidgets.QFormLayout(opt)
        self.model = QtWidgets.QComboBox()
        for key, label in core.MODELS.items():
            self.model.addItem(tr(label), key)
        self.model.setCurrentIndex(self.model.findData("rational_polynomial"))
        self.accept_all = QtWidgets.QCheckBox(tr("Accept every view (no diversity filter)"))
        self.reject = QtWidgets.QCheckBox(tr("Automatically reject outlier views"))
        self.reject.setChecked(True)
        self.speed = QtWidgets.QDoubleSpinBox(decimals=1, minimum=0, maximum=100,
                                              value=4.0, suffix=" px")
        self.speed.setToolTip(
            tr("Maximum target movement between two frames (0 = off). Avoids blurred samples."))
        f.addRow(tr("Model"), self.model)
        advanced = QtWidgets.QWidget(visible=False)
        adv = QtWidgets.QFormLayout(advanced)
        adv.setContentsMargins(0, 0, 0, 0)
        adv.addRow(tr("Max movement"), self.speed)
        adv.addRow(self.accept_all)
        adv.addRow(self.reject)
        toggle = QtWidgets.QToolButton(text=tr("Advanced"), checkable=True, autoRaise=True)
        toggle.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        toggle.setArrowType(QtCore.Qt.RightArrow)
        toggle.toggled.connect(advanced.setVisible)
        toggle.toggled.connect(lambda on: toggle.setArrowType(
            QtCore.Qt.DownArrow if on else QtCore.Qt.RightArrow))
        f.addRow(toggle)
        f.addRow(advanced)
        side.addWidget(opt)

        # Progress
        self.coverage_box = QtWidgets.QGroupBox()
        g = QtWidgets.QGridLayout(self.coverage_box)
        self.bars = []
        for i, name in enumerate(core.PARAM_NAMES):
            bar = QtWidgets.QProgressBar(maximum=100, format=f"{tr(name)}  %p%")
            bar.setTextVisible(True)
            g.addWidget(bar, i // 2, i % 2)
            self.bars.append(bar)
        side.addWidget(self.coverage_box)

        self.undistort = QtWidgets.QCheckBox(tr("Rectified preview"), checked=True)
        self.undistort.toggled.connect(lambda _: self._rebuild_maps())
        self.alpha = QtWidgets.QSlider(QtCore.Qt.Horizontal, minimum=0, maximum=100)
        self.alpha.valueChanged.connect(lambda _: self._rebuild_maps())
        alpha_row = QtWidgets.QHBoxLayout()
        alpha_row.addWidget(self.undistort)
        alpha_row.addWidget(QtWidgets.QLabel(tr("Scale (alpha)")))
        alpha_row.addWidget(self.alpha)
        side.addLayout(alpha_row)

        self.intrinsics = IntrinsicsView()
        side.addWidget(self.intrinsics)
        side.addStretch(1)

        panel = QtWidgets.QWidget()
        panel.setLayout(side)
        scroll = QtWidgets.QScrollArea(widgetResizable=True)
        scroll.setWidget(panel)

        # Header and actions stay fixed, above and below the scrolling part
        header = QtWidgets.QHBoxLayout()
        self.back_btn = QtWidgets.QPushButton("← Rig")
        self.back_btn.clicked.connect(self._back)
        self.camera_label = QtWidgets.QLabel()
        self.camera_label.setTextFormat(QtCore.Qt.PlainText)
        self.camera_label.setStyleSheet("font-size:16px;font-weight:bold;")
        self.retry_btn = QtWidgets.QPushButton(tr("Retry"))
        self.retry_btn.clicked.connect(self._start_worker)
        header.addWidget(self.back_btn)
        header.addWidget(self.camera_label, 1)
        header.addWidget(self.retry_btn)

        buttons = QtWidgets.QHBoxLayout()
        self.reset_btn = QtWidgets.QPushButton(tr("Reset"))
        self.reset_btn.clicked.connect(self._restart)
        self.save_btn = QtWidgets.QPushButton(tr("SAVE"))
        self.save_btn.setToolTip(tr("Save to the rig file (once the 4 bars are at 100%)"))
        self.save_btn.clicked.connect(self._save)
        buttons.addWidget(self.reset_btn)
        buttons.addWidget(self.save_btn, 1)

        right = QtWidgets.QWidget()
        right.setFixedWidth(420)
        column = QtWidgets.QVBoxLayout(right)
        column.setContentsMargins(0, 0, 0, 0)
        column.addLayout(header)
        column.addWidget(scroll, 1)
        column.addLayout(buttons)

        splitter = QtWidgets.QHBoxLayout()
        central = QtWidgets.QWidget()
        splitter.addWidget(self.video, 1)
        splitter.addWidget(right)
        central.setLayout(splitter)
        self.calib_page = central
        self.rig_page = RigPage()
        self.rig_page.calibrate_requested.connect(self._open_camera)
        self.rig_page.about_requested.connect(self._about)
        self.rig_page.language_requested.connect(self._change_language)
        self.pages = QtWidgets.QStackedWidget()
        self.pages.addWidget(self.rig_page)
        self.pages.addWidget(self.calib_page)
        self.setCentralWidget(self.pages)
        self.statusBar().showMessage(tr("Ready"))
        self._update_ui()

    def _pattern_changed(self):
        pattern = self.pattern.currentData()
        names = {"charuco": tr("Squares"), "chessboard": tr("Inner corners")}
        self.grid_label.setText(names.get(pattern, tr("Circles")))
        self.cols.setToolTip(tr("Horizontal (columns)"))
        self.rows.setToolTip(tr("Vertical (rows)"))
        charuco = pattern == "charuco"
        self.size_label.setText(tr("Side / marker") if charuco else tr("Side / spacing"))
        self.square.setToolTip(tr("Square side") if charuco else tr("Side / spacing"))
        self.marker.setToolTip(tr("Marker side"))
        for w in (self.marker, *self.dict_row):
            w.setVisible(charuco)
        if charuco and self.cols.value() == 9 and self.rows.value() == 6:
            self.cols.setValue(7)
            self.rows.setValue(5)

    def _update_ui(self):
        full = all(v >= 1.0 for v in self.db.progress())
        ready = full and self.calib is not None and not self.from_file
        self.save_btn.setEnabled(ready)
        self.save_btn.setStyleSheet(
            "font-weight:bold;background:palette(highlight);"
            "color:palette(highlighted-text);" if ready else "")
        for bar, value in zip(self.bars, self.db.progress()):
            bar.setValue(int(value * 100))
        self.coverage_box.setTitle(tr("Coverage · {count} samples").format(count=len(self.db)))

    # ----------------------------------------------------------- Settings
    def _setting_widgets(self) -> dict:
        # Order matters: the target type must be set before its sizes.
        return {"pattern": self.pattern, "cols": self.cols, "rows": self.rows,
                "square_mm": self.square, "marker_mm": self.marker,
                "dictionary": self.dict_combo, "model": self.model,
                "max_speed_px": self.speed, "accept_all": self.accept_all,
                "reject_outliers": self.reject}

    def _load_settings(self):
        stored = settings.load(self.settings_path)
        for key, widget in self._setting_widgets().items():
            if key not in stored:
                continue
            value = stored[key]
            try:
                if isinstance(widget, QtWidgets.QComboBox):
                    index = (widget.findData(value) if widget.itemData(0) is not None
                             else widget.findText(str(value)))
                    if index >= 0:
                        widget.setCurrentIndex(index)
                elif isinstance(widget, QtWidgets.QCheckBox):
                    widget.setChecked(bool(value))
                else:
                    widget.setValue(type(widget.value())(value))
            except (TypeError, ValueError):
                pass  # invalid value: keep the default

    def _connect_settings(self):
        for key, widget in self._setting_widgets().items():
            if isinstance(widget, QtWidgets.QComboBox):
                signal = widget.currentIndexChanged
            elif isinstance(widget, QtWidgets.QCheckBox):
                signal = widget.toggled
            else:
                widget.setKeyboardTracking(False)  # not on every typed digit
                signal = widget.valueChanged
            signal.connect(lambda *_, k=key: self._setting_changed(k))

    def _setting_changed(self, key: str):
        values = {}
        for name, widget in self._setting_widgets().items():
            if isinstance(widget, QtWidgets.QComboBox):
                data = widget.currentData()
                values[name] = widget.currentText() if data is None else data
            elif isinstance(widget, QtWidgets.QCheckBox):
                values[name] = widget.isChecked()
            else:
                values[name] = widget.value()
        try:
            # keep the keys that have no widget here, such as the language
            settings.save(self.settings_path, {**settings.load(self.settings_path), **values})
        except OSError as exc:
            self.statusBar().showMessage(tr("Settings not saved: {error}").format(error=exc))
        if key in ("model", "reject_outliers"):
            if self.db.samples:
                self.stale = True
                self._calibrate()
        elif key not in ("max_speed_px", "accept_all") and self.worker:
            self._apply_board()

    def _apply_board(self):
        """Applies the configured target; if it changed, the collected samples are void."""
        try:
            board = self._make_board()
            Detector(board)  # validates the configuration
        except Exception as exc:  # noqa: BLE001
            board = None
            self.statusBar().showMessage(tr("Invalid target: {error}").format(error=exc))
        if board != self.board:
            self.board = board
            self._restart()
        if self.worker:
            self.worker.board = board

    # ---------------------------------------------------------- Navigation
    def _open_camera(self, name: str, entry: dict):
        self.camera, self.entry = name, entry
        self.camera_label.setText(name)
        self.setWindowTitle(f"{name} - Intrinsics Calibrator - Mesh AR")
        self.board = None
        self.undistort.setChecked(True)
        self._restart()
        self.pages.setCurrentWidget(self.calib_page)
        self._start_worker()

    def _restart(self):
        """Resets the samples and goes back to the saved calibration, if any."""
        self._reset()
        if "camera_matrix" not in self.entry or rig.source_changed(self.entry):
            return
        try:
            self.calib = core.from_camera_info(self.entry)
        except (KeyError, TypeError, ValueError):
            return
        self.from_file = True
        self.intrinsics.set_values(self.calib)
        self.intrinsics.set_state(tr("Calibration saved in the rig"))
        self._rebuild_maps()

    def _start_worker(self):
        if self.worker:
            return
        self.retry_btn.hide()
        self.video.clear_frame()
        self.statusBar().showMessage(tr("Opening the camera…"))
        self.prev_corners = None
        width, height = rig.resolution(self.entry)
        self.worker = CaptureWorker(str(self.entry.get("source", "0")), width, height, None)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.ended.connect(self._on_ended)
        self._apply_board()
        self.worker.start()

    def _back(self):
        if not self._may_discard():
            return
        self._stop_worker()
        self._reset()
        self.setWindowTitle("Intrinsics Calibrator - Mesh AR")
        self.statusBar().showMessage(tr("Ready"))
        self.rig_page.reload(select=self.camera)
        self.pages.setCurrentWidget(self.rig_page)

    def _may_discard(self) -> bool:
        """True if there are no unsaved samples, or the user accepts to lose them."""
        return not self.unsaved or QtWidgets.QMessageBox.question(
            self, tr("Unsaved data"),
            tr("Leave without saving? The samples of “{name}” will be lost.")
            .format(name=self.camera)
        ) == QtWidgets.QMessageBox.Yes

    def _stop_worker(self):
        worker, self.worker = self.worker, None
        if worker:
            worker.frame_ready.disconnect(self._on_frame)
            worker.ended.disconnect(self._on_ended)
            worker.stop()
            worker.wait()

    # ------------------------------------------------------------- Capture
    def _make_board(self) -> Board:
        return Board(self.pattern.currentData(), self.cols.value(), self.rows.value(),
                     self.square.value() / 1000, self.marker.value() / 1000,
                     self.dict_combo.currentText())

    def _on_ended(self, message: str):
        if self.worker:
            self.worker.wait()
            self.worker = None
        self.video.clear_frame(message or tr("Camera closed"))
        self.statusBar().showMessage(message or tr("Camera closed"))
        self.retry_btn.show()

    def _on_frame(self, frame: np.ndarray, det: Detection | None, board: Board | None):
        worker = self.worker
        if worker is None:  # frame still queued after leaving the page
            return
        try:
            # ignore a detection made with the previous target
            self._process(frame, det if board == self.board else None)
        except Exception as exc:  # noqa: BLE001
            self.statusBar().showMessage(tr("Error: {error}").format(error=exc))
        worker.ack()

    def _process(self, frame: np.ndarray, det: Detection | None):
        view = frame.copy()
        if self.coverage is None or self.coverage.shape[:2] != frame.shape[:2]:
            self.coverage = np.zeros(frame.shape[:2], np.uint8)
        view[self.coverage > 0] = (0.75 * view[self.coverage > 0]
                                   + 0.25 * np.array((0, 200, 0))).astype(np.uint8)
        message = tr("Target not detected") if self.board else tr("Invalid target")
        if det is not None:
            self._draw(view, det)
            message = self._try_add(frame, det)
        else:
            self.prev_corners = None
        self.statusBar().showMessage(message)
        if self.maps is not None and self.calib.image_size == (frame.shape[1], frame.shape[0]):
            view = cv2.remap(view, *self.maps, cv2.INTER_LINEAR)
        self.video.show_bgr(view)

    def _draw(self, view: np.ndarray, det: Detection):
        b = self.board
        if b.pattern != "charuco" and len(det.ids) == b.cols * b.rows:
            cv2.drawChessboardCorners(view, (b.cols, b.rows), det.corners, True)
        else:
            for x, y in det.corners.reshape(-1, 2):
                cv2.circle(view, (int(x), int(y)), 4, (0, 255, 255), -1, cv2.LINE_AA)

    def _try_add(self, frame: np.ndarray, det: Detection) -> str:
        max_speed = self.speed.value()
        pts = det.corners.reshape(-1, 2)
        prev, self.prev_corners = self.prev_corners, pts
        if max_speed > 0 and (
                prev is None or prev.shape != pts.shape
                or np.linalg.norm(pts - prev, axis=1).mean() > max_speed):
            return tr("Target detected - hold still")
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        added = self.db.add(self.board, det, gray, filter_similar=not self.accept_all.isChecked())
        if not added:
            return tr("Target detected - pose already captured, move or tilt it")
        hull = cv2.convexHull(pts.astype(np.int32))
        cv2.fillConvexPoly(self.coverage, hull, 255)
        self.unsaved = self.stale = True
        self._update_ui()
        self._calibrate()
        return tr("Sample {count} captured").format(count=len(self.db))

    # --------------------------------------------------------- Calibration
    def _calibrate(self):
        """Calibrates on the current samples; if already running, restarts when it finishes."""
        if self.calib_thread or not self.stale or len(self.db) < 3:
            return
        self.stale = False
        self.calib_thread = CalibrationThread(
            self.generation, self.board, list(self.db.samples), self.db.image_size,
            self.model.currentData(), self.reject.isChecked())
        self.calib_thread.done.connect(self._calib_done)
        self.calib_thread.failed.connect(self._calib_failed)
        self.intrinsics.set_state(tr("Calibrating…"))
        self.calib_thread.start()

    def _finish_calib_thread(self) -> bool:
        """True if the result still refers to the current samples."""
        thread, self.calib_thread = self.calib_thread, None
        thread.wait()
        return thread.generation == self.generation

    def _calib_failed(self, message: str):
        if self._finish_calib_thread():
            self.intrinsics.set_state(tr("More varied views are needed to calibrate"))
            self.intrinsics.setToolTip(message)
        self._calibrate()

    def _calib_done(self, calib: core.Calibration, lin_err: float):
        if self._finish_calib_thread():
            self.calib, self.from_file = calib, False
            total = len(calib.used) + len(calib.rejected)
            self.intrinsics.set_values(calib, lin_err, f"{len(calib.used)} / {total}")
            self.intrinsics.set_state(tr("Calibration from the current samples"))
            self.intrinsics.setToolTip("")
            self._rebuild_maps()
            self._update_ui()
        self._calibrate()

    def _rebuild_maps(self):
        self.maps = None
        if self.calib and self.undistort.isChecked():
            try:
                self.maps = self.calib.rectify_maps(self.alpha.value() / 100)
            except cv2.error:
                pass  # calibration still too rough: preview left unrectified

    def _save(self):
        name = self.camera
        try:
            old = rig.load(self.rig_page.path)["cameras"].get(name, {})
            if "camera_matrix" in old and QtWidgets.QMessageBox.question(
                    self, tr("Camera already calibrated"),
                    tr("Replace the calibration of “{name}”?").format(name=name)
            ) != QtWidgets.QMessageBox.Yes:
                return
            entry = core.camera_info(self.calib, name, self.alpha.value() / 100)
            entry["source"] = str(self.entry.get("source", "0"))
            entry["resolution"] = list(self.calib.image_size)
            entry["rms"] = self.calib.rms
            entry["calibrated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
            rig.put_camera(self.rig_page.path, name, {**old, **entry})
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(self, tr("Save failed"), str(exc))
            return
        self.unsaved = False
        self._back()
        self.statusBar().showMessage(tr("Calibration of “{name}” saved in the rig").format(name=name))

    def _reset(self):
        self.db.clear()
        self.calib = self.maps = self.coverage = self.prev_corners = None
        self.unsaved = self.from_file = self.stale = False
        self.generation += 1
        self.intrinsics.clear()
        self.intrinsics.setToolTip("")
        self._update_ui()

    def _export_board(self):
        try:
            svg = board_svg(self._make_board())
        except Exception as exc:  # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, tr("Invalid target"), str(exc))
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, tr("Save target"), "target.svg",
                                                        "SVG (*.svg)")
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(svg)
            self.statusBar().showMessage(tr("Print at 100% (actual size) and check the side with a ruler"))

    def closeEvent(self, event):
        if not self._may_discard():
            event.ignore()
            return
        self._stop_worker()
        if self.calib_thread:
            self.calib_thread.wait(10000)
        super().closeEvent(event)


def create_app() -> QtWidgets.QApplication:
    """The application with its main window, ready to run."""
    if sys.platform == "win32":  # correct icon in the taskbar
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MeshAR.IntrinsicsCalibrator")
    app = QtWidgets.QApplication(sys.argv)
    theme.apply(app)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setWindowIcon(app_icon())
    use_language(app, preferred_language())
    app.window = MainWindow()
    app.window.showMaximized()
    return app


def main():
    sys.exit(create_app().exec())
