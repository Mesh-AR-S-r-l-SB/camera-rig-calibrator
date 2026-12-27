"""End-to-end check of the application from the inside: `--self-test report.json`.

It is how the built executable is tested. The caller prepares a LOCALAPPDATA folder holding one
camera whose source is a video of the target; the check drives the real window from that video to
the saved calibration, then exercises what depends on bundled files.
The report is a JSON file, because the windowed executable has no console.
"""
from __future__ import annotations

import json
import os
import sys
import time
import traceback
from pathlib import Path

TIMEOUT = 180  # seconds for the whole capture


def run(report_path: str) -> int:
    """Writes {"frozen", "passed", "errors"} and returns the exit code."""
    report = {"frozen": bool(getattr(sys, "frozen", False)), "passed": [], "errors": []}
    try:
        _check(report)
    except Exception:  # noqa: BLE001 - goes into the report
        report["errors"].append(traceback.format_exc())
    Path(report_path).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 1 if report["errors"] else 0


def _check(report: dict):
    import cv2
    import numpy as np
    from PySide6 import QtCore, QtGui, QtSvg, QtWidgets

    from . import app as application
    from . import resources
    from .i18n import tr
    from .storage.models import Model, Pattern
    from .storage.rig import RigStore
    from .ui import theme
    from .ui.about import LicensesDialog
    from .vision import calibration
    from .vision.board import Board, Detector, board_svg

    def expect(condition, name: str):
        report["passed" if condition else "errors"].append(name)

    # Nothing may wait for a user, and errors inside Qt slots must not go unnoticed
    def unexpected(parent, title, text, *args):
        report["errors"].append(f"unexpected dialog: {title}: {text}")
        return QtWidgets.QMessageBox.No

    QtWidgets.QMessageBox.warning = QtWidgets.QMessageBox.question = unexpected
    sys.excepthook = lambda *exc: report["errors"].append("".join(traceback.format_exception(*exc)))
    # On Linux opencv-python points Qt at its own plugins, which lack the offscreen one
    if "cv2" in os.environ.get("QT_QPA_PLATFORM_PLUGIN_PATH", ""):
        del os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"]

    app = application.create_app()

    def wait(condition, what: str):
        end = time.monotonic() + TIMEOUT
        while not condition():
            if time.monotonic() > end:
                raise TimeoutError(what)
            app.processEvents(QtCore.QEventLoop.AllEvents, 50)
            time.sleep(0.005)

    # From the camera list to the saved calibration
    window = app.window
    table = window.rig_page.table
    page = window.calib_page
    expect(table.rowCount() == 1, "camera file read")
    table.selectRow(0)
    table.cellDoubleClicked.emit(0, 0)
    wait(lambda: page.worker is None and page.calib_thread is None, "capture of the video")
    session = page.session
    samples, board, size = list(session.db.samples), session.board, session.db.image_size
    expect(samples, "samples captured from the video")
    expect(page.save_btn.isEnabled(), "coverage complete and SAVE enabled")
    page.save_btn.click()
    camera = next(iter(RigStore().cameras.values()))
    expect(camera.is_calibrated, "calibration saved")

    for model in Model:
        expect(calibration.calibrate(board, samples, size, model).intrinsics.rms < 1.0, f"model {model}")

    # Printable targets: generated, drawn by Qt and detected again
    for pattern in Pattern:
        cols, rows = (7, 5) if pattern == Pattern.CHARUCO else (4, 11) if pattern == Pattern.ACIRCLES else (9, 6)
        target = Board(pattern, cols, rows, 0.02, 0.015)
        renderer = QtSvg.QSvgRenderer(QtCore.QByteArray(board_svg(target).encode()))
        image = QtGui.QImage(renderer.defaultSize() * (1200 / renderer.defaultSize().width()),
                             QtGui.QImage.Format_Grayscale8)
        image.fill(QtCore.Qt.white)
        painter = QtGui.QPainter(image)
        renderer.render(painter)
        painter.end()
        gray = np.frombuffer(image.constBits(), np.uint8).reshape(
            image.height(), image.bytesPerLine())[:, :image.width()].copy()
        gray = cv2.copyMakeBorder(gray, 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=255)
        expect(Detector(target).detect(gray) is not None, f"target {pattern}")

    # Bundled files
    expect(not resources.app_icon().pixmap(32, 32).isNull(), "application icon")
    expect(not QtGui.QPixmap(resources.resource_path("logo.png")).isNull(), "logo")
    logo = theme.company_logo(resources.resource_path("mesh-ar.svg"), 22).pixmap()
    expect(logo.width() > 1, "company logo")
    for code in theme.FLAGS:
        expect(not theme.flag(code).pixmap(theme.FLAG_SIZE).isNull(), f"flag {code}")
    def read_licences():
        dialog = app.activeModalWidget()
        expect(isinstance(dialog, LicensesDialog), "Licences window")
        if not isinstance(dialog, LicensesDialog):
            return
        for row, path in enumerate(dialog.files):
            dialog.list.setCurrentRow(row)
            expect(dialog.text.toPlainText().strip(), f"licence text {path.name}")
        dialog.reject()

    def use_about():
        dialog = app.activeModalWidget()
        expect(dialog is not None, "About dialog")
        if not dialog:
            return
        button = next((b for b in dialog.findChildren(QtWidgets.QPushButton)
                       if b.text() == tr("Licences")), None)
        expect(button, "Licences button")
        if button:
            QtCore.QTimer.singleShot(500, read_licences)
            button.click()  # returns when the Licences window is closed
        dialog.accept()

    QtCore.QTimer.singleShot(500, use_about)
    window.about()

    # Language change rebuilds the window and loads Qt's own translation
    window.change_language("en")
    window = app.window
    window.change_language("it")
    expect(not app.translator.isEmpty(), "Qt translation")
    app.window.close()
