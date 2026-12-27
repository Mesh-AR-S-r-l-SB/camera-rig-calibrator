"""What the two calibration pages have in common: settings, calibration jobs, leaving and saving."""
from __future__ import annotations

from collections.abc import Callable

from PySide6 import QtCore, QtWidgets

from ..i18n import tr
from ..session import Session
from .setup_panel import SetupPanel
from .workers import CalibrationThread


class SessionPage(QtWidgets.QWidget):
    """Page that drives a calibration session; a subclass shows what it collects and computes."""

    message = QtCore.Signal(str)  # for the status bar

    def __init__(self, session: Session, with_model: bool = True):
        super().__init__()
        self.session = session
        self.calib_thread: CalibrationThread | None = None
        self.setup = SetupPanel(session, with_model)
        self.setup.changed.connect(self._setting_changed)
        self.setup.message.connect(self.message)

    # ---------------------------------------------------------------- UI
    def _side_column(self, header: list[QtWidgets.QWidget], title: QtWidgets.QLabel,
                     widgets: list, save_tooltip: str) -> QtWidgets.QWidget:
        """The column beside the images: header, settings and results, actions.

        `header` are the widgets after the title; `widgets` (or layouts) go below the settings.
        """
        side = QtWidgets.QVBoxLayout()
        side.addWidget(self.setup)
        for item in widgets:
            if isinstance(item, QtWidgets.QLayout):
                side.addLayout(item)
            else:
                side.addWidget(item)
        side.addStretch(1)
        panel = QtWidgets.QWidget()
        panel.setLayout(side)
        scroll = QtWidgets.QScrollArea(widgetResizable=True)
        scroll.setWidget(panel)

        # Header and actions stay fixed, above and below the scrolling part
        top = QtWidgets.QHBoxLayout()
        self.back_btn = QtWidgets.QPushButton("← Rig")
        self.back_btn.clicked.connect(self._back)
        title.setStyleSheet("font-size:16px;font-weight:bold;")
        top.addWidget(self.back_btn)
        top.addWidget(title, 1)
        for widget in header:
            top.addWidget(widget)

        buttons = QtWidgets.QHBoxLayout()
        self.reset_btn = QtWidgets.QPushButton(tr("Reset"))
        self.reset_btn.clicked.connect(self._restart)
        self.save_btn = QtWidgets.QPushButton(tr("SAVE"))
        self.save_btn.setToolTip(save_tooltip)
        self.save_btn.clicked.connect(self._save)
        buttons.addWidget(self.reset_btn)
        buttons.addWidget(self.save_btn, 1)

        right = QtWidgets.QWidget()
        right.setFixedWidth(420)
        column = QtWidgets.QVBoxLayout(right)
        column.setContentsMargins(0, 0, 0, 0)
        column.addLayout(top)
        column.addWidget(scroll, 1)
        column.addLayout(buttons)
        return right

    def _update_ui(self):
        """Shows what has been collected and computed."""
        ready = self.session.ready
        self.save_btn.setEnabled(ready)
        self.save_btn.setStyleSheet(
            "font-weight:bold;background:palette(highlight);"
            "color:palette(highlighted-text);" if ready else "")

    def _show_session(self):
        """Aligns the panel with a session just opened or reset."""
        raise NotImplementedError

    # ----------------------------------------------------------- Settings
    def _setting_changed(self, key: str):
        if key in ("model", "reject_outliers"):
            self.session.invalidate()
            self._calibrate()
        elif key not in ("max_speed_px", "accept_all") and self._capturing():
            self._apply_board()

    def _capturing(self) -> bool:
        """True if the cameras are being read."""
        return True

    def _apply_board(self):
        """Applies the configured target; if it changed, what was collected is void."""
        changed, error = self.session.update_board()
        if error:
            self.message.emit(tr("Invalid target: {error}").format(error=error))
        self._board_applied(changed, error)

    def _board_applied(self, changed: bool, error: str):
        raise NotImplementedError

    # ---------------------------------------------------------- Navigation
    def _restart(self):
        """Drops what has been collected and starts again."""
        self.session.reset()
        self._show_session()

    def _back(self):
        if self._may_discard():
            self._leave()

    def _leave(self):
        """Closes cameras and session, and goes back to the rig."""
        raise NotImplementedError

    def shutdown(self) -> bool:
        """Stops cameras and calibration before closing; False if the user wants to stay."""
        if not self._may_discard():
            return False
        self._stop_capture()
        if self.calib_thread:
            self.calib_thread.wait(10000)
        return True

    def _stop_capture(self):
        """Closes the cameras."""
        raise NotImplementedError

    def _may_discard(self) -> bool:
        """True if there is nothing unsaved, or the user accepts to lose it."""
        return not self.session.unsaved or QtWidgets.QMessageBox.question(
            self, tr("Unsaved data"), self._discard_question()
        ) == QtWidgets.QMessageBox.Yes

    def _discard_question(self) -> str:
        raise NotImplementedError

    # ------------------------------------------------------------- Saving
    def _save(self):
        try:
            warning = self.session.save_warning()
            if warning and QtWidgets.QMessageBox.question(
                    self, *warning) != QtWidgets.QMessageBox.Yes:
                return
            self.session.save()
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(self, tr("Save failed"), str(exc))
            return
        saved = self._saved_message()  # says what was saved, so before leaving it
        self._leave()
        self.message.emit(saved)

    def _saved_message(self) -> str:
        raise NotImplementedError

    # --------------------------------------------------------- Calibration
    def _calibrate(self):
        """Calibrates on what is collected; if already running, restarts when it finishes."""
        job = None if self.calib_thread else self.session.next_job()
        if job is None:
            return
        self.calib_thread = CalibrationThread(job)
        self.calib_thread.done.connect(self._calib_done)
        self.calib_thread.failed.connect(self._calib_failed)
        self._calibration_started()
        self.calib_thread.start()

    def _finish_calib_thread(self) -> Callable:
        """Waits for the thread and returns the job it has done."""
        thread, self.calib_thread = self.calib_thread, None
        thread.wait()
        return thread.job

    def _calib_failed(self, message: str):
        if self._finish_calib_thread() is self.session.job:
            self._calibration_failed(message)
        self._calibrate()

    def _calib_done(self, result):
        if self.session.accept(self._finish_calib_thread(), result):
            self._calibration_done(result)
        self._calibrate()

    def _calibration_started(self):
        """Tells that a calibration is running."""

    def _calibration_done(self, result):
        raise NotImplementedError

    def _calibration_failed(self, message: str):
        raise NotImplementedError
