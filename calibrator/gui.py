"""Interfaccia grafica (PySide6) per la calibrazione degli intrinseci."""
from __future__ import annotations

import os
import sys
import threading

import cv2
import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from . import core
from .board import ARUCO_DICTS, PATTERNS, Board, Detection, Detector, board_svg
from .sources import CameraSource, FolderSource, Source, VideoSource


class CaptureWorker(QtCore.QThread):
    """Legge i frame e cerca il target; attende che la GUI abbia finito con il frame."""
    frame_ready = QtCore.Signal(object, object)
    ended = QtCore.Signal(str)

    def __init__(self, source: Source, board: Board):
        super().__init__()
        self.source, self.board = source, board
        self._ack = threading.Event()
        self._stop = False

    def ack(self):
        self._ack.set()

    def stop(self):
        self._stop = True
        self._ack.set()

    def run(self):
        message = ""
        try:
            detector = Detector(self.board)
            while not self._stop:
                frame = self.source.read()
                if frame is None:
                    message = "Sorgente terminata" if not self.source.live else "Camera non disponibile"
                    break
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                self._ack.clear()
                self.frame_ready.emit(frame, detector.detect(gray))
                while not self._ack.wait(0.05):
                    if self._stop:
                        break
        except Exception as exc:  # noqa: BLE001 - mostrato all'utente
            message = f"Errore: {exc}"
        finally:
            self.source.close()
        self.ended.emit(message)


class CalibrationThread(QtCore.QThread):
    done = QtCore.Signal(object, float)
    failed = QtCore.Signal(str)

    def __init__(self, board, samples, size, model, reject):
        super().__init__()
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
        super().__init__("Avvia una sorgente per iniziare")
        self.setAlignment(QtCore.Qt.AlignCenter)
        self.setMinimumSize(480, 360)
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Ignored)
        self.setStyleSheet("background:#202020;color:#aaa;")
        self._pix: QtGui.QPixmap | None = None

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
        self.live = False
        self.auto_done_at = 0
        self._build_ui()
        self.statusBar().addPermanentWidget(QtWidgets.QLabel(f"{APP_NAME} · {ORG_NAME}  "))
        self.menuBar().addMenu("?").addAction("Informazioni su…", self._about)
        self.resize(1250, 780)

    def _about(self):
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle("Informazioni")
        box.setIconPixmap(QtGui.QPixmap(resource_path("logo.png")).scaled(
            96, 96, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))
        box.setText(f"<b>{APP_NAME}</b><br>Sviluppato da <b>{ORG_LEGAL}</b><br>"
                    f"Via Nino Dall'Oro 6, 26900 Lodi (LO) · P.IVA 14970200961<br>"
                    f'<a href="{ORG_SITE}">mesh-ar.dev</a><br>© 2026 {ORG_LEGAL}')
        box.setTextFormat(QtCore.Qt.RichText)
        box.exec()

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        self.video = VideoLabel()
        side = QtWidgets.QVBoxLayout()

        # Sorgente
        src = QtWidgets.QGroupBox("Sorgente")
        f = QtWidgets.QFormLayout(src)
        self.src_type = QtWidgets.QComboBox()
        self.src_type.addItems(["Camera", "Video", "Cartella di immagini"])
        self.src_type.currentIndexChanged.connect(self._src_type_changed)
        self.src_edit = QtWidgets.QLineEdit("0")
        self.src_edit.setToolTip("Indice camera (0, 1, ...), URL RTSP/HTTP, o percorso")
        browse = QtWidgets.QToolButton(text="…")
        browse.clicked.connect(self._browse)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.src_edit)
        row.addWidget(browse)
        self.res_w = QtWidgets.QSpinBox(maximum=7680, specialValueText="auto")
        self.res_h = QtWidgets.QSpinBox(maximum=4320, specialValueText="auto")
        self.res_w.setValue(1280)
        self.res_h.setValue(720)
        res = QtWidgets.QHBoxLayout()
        res.addWidget(self.res_w)
        res.addWidget(QtWidgets.QLabel("×"))
        res.addWidget(self.res_h)
        self.res_row = QtWidgets.QWidget()
        self.res_row.setLayout(res)
        res.setContentsMargins(0, 0, 0, 0)
        f.addRow("Tipo", self.src_type)
        f.addRow("Origine", row)
        f.addRow("Risoluzione", self.res_row)
        self.start_btn = QtWidgets.QPushButton("Avvia")
        self.start_btn.clicked.connect(self._toggle_run)
        f.addRow(self.start_btn)
        side.addWidget(src)

        # Target
        tgt = QtWidgets.QGroupBox("Target")
        f = QtWidgets.QFormLayout(tgt)
        self.pattern = QtWidgets.QComboBox()
        for key, label in PATTERNS.items():
            self.pattern.addItem(label, key)
        self.pattern.currentIndexChanged.connect(self._pattern_changed)
        self.cols = QtWidgets.QSpinBox(minimum=3, maximum=60, value=9)
        self.rows = QtWidgets.QSpinBox(minimum=3, maximum=60, value=6)
        self.square = QtWidgets.QDoubleSpinBox(decimals=2, minimum=0.1, maximum=2000,
                                               value=25.0, suffix=" mm")
        self.marker = QtWidgets.QDoubleSpinBox(decimals=2, minimum=0.1, maximum=2000,
                                               value=18.0, suffix=" mm")
        self.dict_combo = QtWidgets.QComboBox()
        self.dict_combo.addItems(ARUCO_DICTS)
        self.dict_combo.setCurrentText("DICT_5X5_250")
        self.cols_label = QtWidgets.QLabel()
        self.rows_label = QtWidgets.QLabel()
        f.addRow("Tipo", self.pattern)
        f.addRow(self.cols_label, self.cols)
        f.addRow(self.rows_label, self.rows)
        f.addRow("Lato / passo", self.square)
        self.marker_row = (QtWidgets.QLabel("Marker"), self.marker)
        self.dict_row = (QtWidgets.QLabel("Dizionario"), self.dict_combo)
        f.addRow(*self.marker_row)
        f.addRow(*self.dict_row)
        gen = QtWidgets.QPushButton("Genera target stampabile (SVG)…")
        gen.clicked.connect(self._export_board)
        f.addRow(gen)
        self.target_form = f
        side.addWidget(tgt)
        self._pattern_changed()

        # Opzioni
        opt = QtWidgets.QGroupBox("Calibrazione")
        f = QtWidgets.QFormLayout(opt)
        self.model = QtWidgets.QComboBox()
        for key, label in core.MODELS.items():
            self.model.addItem(label, key)
        self.name_edit = QtWidgets.QLineEdit("camera")
        self.accept_all = QtWidgets.QCheckBox("Accetta tutte le viste (no filtro diversità)")
        self.reject = QtWidgets.QCheckBox("Scarta automaticamente le viste anomale")
        self.reject.setChecked(True)
        self.auto = QtWidgets.QCheckBox("Calibra automaticamente a copertura completa")
        self.auto.setChecked(True)
        self.speed = QtWidgets.QDoubleSpinBox(decimals=1, minimum=0, maximum=100,
                                              value=4.0, suffix=" px")
        self.speed.setToolTip("Movimento massimo del target tra due frame (0 = disattivato). "
                              "Evita campioni mossi con camere live.")
        f.addRow("Modello", self.model)
        f.addRow("Nome camera", self.name_edit)
        f.addRow("Max movimento", self.speed)
        f.addRow(self.accept_all)
        f.addRow(self.reject)
        f.addRow(self.auto)
        side.addWidget(opt)

        # Progresso
        prog = QtWidgets.QGroupBox("Copertura")
        v = QtWidgets.QVBoxLayout(prog)
        self.bars = []
        for name in core.PARAM_NAMES:
            bar = QtWidgets.QProgressBar(maximum=100, format=f"{name}  %p%")
            bar.setTextVisible(True)
            v.addWidget(bar)
            self.bars.append(bar)
        self.count_label = QtWidgets.QLabel()
        v.addWidget(self.count_label)
        side.addWidget(prog)

        # Azioni
        buttons = QtWidgets.QHBoxLayout()
        self.calib_btn = QtWidgets.QPushButton("CALIBRA")
        self.save_btn = QtWidgets.QPushButton("SALVA")
        self.reset_btn = QtWidgets.QPushButton("Azzera")
        self.calib_btn.clicked.connect(self._calibrate)
        self.save_btn.clicked.connect(self._save)
        self.reset_btn.clicked.connect(self._reset)
        for b in (self.calib_btn, self.save_btn, self.reset_btn):
            buttons.addWidget(b)
        side.addLayout(buttons)

        self.undistort = QtWidgets.QCheckBox("Anteprima rettificata")
        self.undistort.toggled.connect(lambda _: self._rebuild_maps())
        self.alpha = QtWidgets.QSlider(QtCore.Qt.Horizontal, minimum=0, maximum=100)
        self.alpha.valueChanged.connect(lambda _: self._rebuild_maps())
        alpha_row = QtWidgets.QHBoxLayout()
        alpha_row.addWidget(self.undistort)
        alpha_row.addWidget(QtWidgets.QLabel("Scala (alpha)"))
        alpha_row.addWidget(self.alpha)
        side.addLayout(alpha_row)

        self.result = QtWidgets.QPlainTextEdit(readOnly=True)
        self.result.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont))
        side.addWidget(self.result, 1)

        panel = QtWidgets.QWidget()
        panel.setLayout(side)
        scroll = QtWidgets.QScrollArea(widgetResizable=True)
        scroll.setWidget(panel)
        scroll.setFixedWidth(400)
        splitter = QtWidgets.QHBoxLayout()
        central = QtWidgets.QWidget()
        splitter.addWidget(self.video, 1)
        splitter.addWidget(scroll)
        central.setLayout(splitter)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Pronto")
        self._src_type_changed()
        self._update_ui()

    def _pattern_changed(self):
        pattern = self.pattern.currentData()
        names = {"charuco": ("Quadrati orizzontali", "Quadrati verticali"),
                 "chessboard": ("Angoli interni (col.)", "Angoli interni (righe)")}
        c, r = names.get(pattern, ("Cerchi per riga", "Righe di cerchi"))
        self.cols_label.setText(c)
        self.rows_label.setText(r)
        charuco = pattern == "charuco"
        for w in (*self.marker_row, *self.dict_row):
            w.setVisible(charuco)
        if charuco and self.cols.value() == 9 and self.rows.value() == 6:
            self.cols.setValue(7)
            self.rows.setValue(5)

    def _src_type_changed(self):
        kind = self.src_type.currentIndex()
        self.res_row.setVisible(kind == 0)
        self.src_edit.setText("0" if kind == 0 else "")
        self.accept_all.setChecked(kind != 0)

    def _browse(self):
        kind = self.src_type.currentIndex()
        if kind == 1:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(
                self, "Video", "", "Video (*.mp4 *.avi *.mov *.mkv);;Tutti (*)")
        elif kind == 2:
            path = QtWidgets.QFileDialog.getExistingDirectory(self, "Cartella immagini")
        else:
            return
        if path:
            self.src_edit.setText(path)

    def _update_ui(self):
        running = self.worker is not None
        self.start_btn.setText("Ferma" if running else "Avvia")
        for w in (self.src_type, self.src_edit, self.res_row, self.pattern, self.cols,
                  self.rows, self.square, self.marker, self.dict_combo):
            w.setEnabled(not running)
        busy = self.calib_thread is not None
        self.calib_btn.setEnabled(len(self.db) >= 3 and not busy)
        self.calib_btn.setStyleSheet(
            "font-weight:bold;background:#2e7d32;color:white;" if self.db.good_enough() else "")
        self.save_btn.setEnabled(self.calib is not None)
        self.undistort.setEnabled(self.calib is not None)
        self.alpha.setEnabled(self.calib is not None)
        for bar, value in zip(self.bars, self.db.progress()):
            bar.setValue(int(value * 100))
        self.count_label.setText(f"Campioni: {len(self.db)}")

    # ------------------------------------------------------- Acquisizione
    def _make_board(self) -> Board:
        return Board(self.pattern.currentData(), self.cols.value(), self.rows.value(),
                     self.square.value() / 1000, self.marker.value() / 1000,
                     self.dict_combo.currentText())

    def _toggle_run(self):
        if self.worker:
            self.worker.stop()
            return
        try:
            board = self._make_board()
            Detector(board)  # valida la configurazione
            kind, text = self.src_type.currentIndex(), self.src_edit.text().strip()
            if not text:
                raise ValueError("Indica la sorgente")
            if kind == 0:
                source = CameraSource(text, self.res_w.value(), self.res_h.value())
            elif kind == 1:
                source = VideoSource(text)
            else:
                source = FolderSource(text)
        except Exception as exc:  # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "Impossibile avviare", str(exc))
            return
        if board != self.board:
            self._reset()
        self.board, self.live = board, source.live
        self.prev_corners = None
        self.worker = CaptureWorker(source, board)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.ended.connect(self._on_ended)
        self.worker.start()
        self._update_ui()

    def _on_ended(self, message: str):
        if self.worker:
            self.worker.wait()
            self.worker = None
        self.statusBar().showMessage(message or "Fermato")
        self._update_ui()

    def _on_frame(self, frame: np.ndarray, det: Detection | None):
        worker = self.worker
        try:
            self._process(frame, det)
        except Exception as exc:  # noqa: BLE001
            self.statusBar().showMessage(f"Errore: {exc}")
            if worker:
                worker.stop()
        if worker:
            worker.ack()

    def _process(self, frame: np.ndarray, det: Detection | None):
        view = frame.copy()
        if self.coverage is None or self.coverage.shape[:2] != frame.shape[:2]:
            self.coverage = np.zeros(frame.shape[:2], np.uint8)
        view[self.coverage > 0] = (0.75 * view[self.coverage > 0]
                                   + 0.25 * np.array((0, 200, 0))).astype(np.uint8)
        message = "Target non rilevato"
        if det is not None:
            self._draw(view, det)
            message = self._try_add(frame, det)
        else:
            self.prev_corners = None
        self.statusBar().showMessage(message)
        if self.maps is not None and self.undistort.isChecked():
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
        if self.live and max_speed > 0 and (
                prev is None or prev.shape != pts.shape
                or np.linalg.norm(pts - prev, axis=1).mean() > max_speed):
            return "Target rilevato - tieni fermo"
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        added = self.db.add(self.board, det, gray, filter_similar=not self.accept_all.isChecked())
        if not added:
            return "Target rilevato - posizione già acquisita, spostalo o inclinalo"
        hull = cv2.convexHull(pts.astype(np.int32))
        cv2.fillConvexPoly(self.coverage, hull, 255)
        self._update_ui()
        self._maybe_auto()
        return f"Campione {len(self.db)} acquisito"

    def _maybe_auto(self):
        if (self.auto.isChecked() and self.db.good_enough() and self.calib_thread is None
                and len(self.db) >= self.auto_done_at + 5):
            self.auto_done_at = len(self.db)
            self._calibrate()

    # ------------------------------------------------------ Calibrazione
    def _calibrate(self):
        if self.calib_thread or len(self.db) < 3:
            return
        self.statusBar().showMessage("Calibrazione in corso…")
        self.calib_thread = CalibrationThread(
            self.board, list(self.db.samples), self.db.image_size,
            self.model.currentData(), self.reject.isChecked())
        self.calib_thread.done.connect(self._calib_done)
        self.calib_thread.failed.connect(self._calib_failed)
        self.calib_thread.start()
        self._update_ui()

    def _finish_calib_thread(self):
        thread, self.calib_thread = self.calib_thread, None
        if thread:
            thread.wait()

    def _calib_failed(self, message: str):
        self._finish_calib_thread()
        self.statusBar().showMessage("Calibrazione fallita")
        self.result.setPlainText(f"Calibrazione fallita:\n{message}")
        self._update_ui()

    def _calib_done(self, calib: core.Calibration, lin_err: float):
        self._finish_calib_thread()
        self.calib = calib
        np.set_printoptions(precision=5, suppress=True, linewidth=60)
        self.result.setPlainText(
            f"RMS riproiezione: {calib.rms:.4f} px\n"
            f"Errore di linearità: {lin_err:.4f} px\n"
            f"Viste usate: {len(calib.used)} / {len(self.db)}"
            f" (scartate: {len(calib.rejected)})\n\n"
            f"Modello: {calib.model}\nK =\n{calib.K}\n\nD = {calib.D}\n")
        self.statusBar().showMessage(f"Calibrazione completata - RMS {calib.rms:.3f} px")
        self.undistort.setChecked(True)
        self._rebuild_maps()
        self._update_ui()

    def _rebuild_maps(self):
        self.maps = (self.calib.rectify_maps(self.alpha.value() / 100)
                     if self.calib and self.undistort.isChecked() else None)

    def _save(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Cartella di destinazione")
        if not folder:
            return
        try:
            out = core.save_results(folder, self.calib, self.board, self.db.samples,
                                    self.name_edit.text().strip() or "camera",
                                    self.alpha.value() / 100)
        except Exception as exc:  # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "Salvataggio fallito", str(exc))
            return
        self.statusBar().showMessage(f"Salvato in {out}")

    def _reset(self):
        self.db.clear()
        self.calib = self.maps = self.coverage = self.prev_corners = None
        self.auto_done_at = 0
        self.undistort.setChecked(False)
        self.result.clear()
        self._update_ui()

    def _export_board(self):
        try:
            svg = board_svg(self._make_board())
        except Exception as exc:  # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "Target non valido", str(exc))
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Salva target", "target.svg",
                                                        "SVG (*.svg)")
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(svg)
            self.statusBar().showMessage("Stampa al 100% (dimensioni reali) e verifica il lato con un righello")

    def closeEvent(self, event):
        if self.worker:
            self.worker.stop()
            self.worker.wait(3000)
        if self.calib_thread:
            self.calib_thread.wait(10000)
        super().closeEvent(event)


def main():
    if sys.platform == "win32":  # icona corretta nella taskbar
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MeshAR.IntrinsicsCalibrator")
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setWindowIcon(app_icon())
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
