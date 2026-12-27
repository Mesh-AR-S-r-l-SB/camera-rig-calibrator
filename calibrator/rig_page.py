"""Pagina iniziale: le camere che compongono il rig."""
from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtWidgets

from . import rig


def resolution_spins(width: int, height: int):
    """I due campi risoluzione (0 = auto) e il widget che li affianca."""
    w = QtWidgets.QSpinBox(maximum=7680, specialValueText="auto", value=width)
    h = QtWidgets.QSpinBox(maximum=4320, specialValueText="auto", value=height)
    row = QtWidgets.QWidget()
    layout = QtWidgets.QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(w, 1)
    layout.addWidget(QtWidgets.QLabel("×"))
    layout.addWidget(h, 1)
    return w, h, row


def soft_highlight(palette) -> str:
    """Colore di selezione tenue: un quarto di evidenziazione sullo sfondo.

    Opaco, per non lasciar trasparire ciò che lo stile disegna sotto la cella.
    """
    base, accent = palette.base().color(), palette.highlight().color()
    channels = zip(base.getRgb()[:3], accent.getRgb()[:3])
    return "#" + "".join(f"{round(b * 0.75 + a * 0.25):02x}" for b, a in channels)


class RowDelegate(QtWidgets.QStyledItemDelegate):
    """La tabella si seleziona per righe: nessuna cella si evidenzia da sola."""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.state &= ~(QtWidgets.QStyle.State_HasFocus | QtWidgets.QStyle.State_MouseOver)


class CameraDialog(QtWidgets.QDialog):
    """Dati di una camera del rig: nome, origine, risoluzione."""

    def __init__(self, parent, title: str, taken: set[str], name: str, entry: dict):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(360)
        self.taken = taken
        self.name = QtWidgets.QLineEdit(name)
        self.source = QtWidgets.QLineEdit(str(entry.get("source", "0")))
        self.source.setToolTip("Indice camera (0, 1, ...), o URL RTSP/HTTP")
        self.width_spin, self.height_spin, res = resolution_spins(*rig.resolution(entry))
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.ok = buttons.button(QtWidgets.QDialogButtonBox.Ok)
        self.error = QtWidgets.QLabel()
        form = QtWidgets.QFormLayout(self)
        form.addRow("Nome", self.name)
        form.addRow("Origine", self.source)
        form.addRow("Risoluzione", res)
        form.addRow(self.error)
        form.addRow(buttons)
        self.name.textChanged.connect(self._validate)
        self.source.textChanged.connect(self._validate)
        self._validate()

    def _validate(self):
        name = self.name.text().strip()
        duplicate = name in self.taken
        self.error.setText("Nome già usato nel rig" if duplicate else "")
        self.ok.setEnabled(bool(name and self.source.text().strip()) and not duplicate)

    def values(self) -> tuple[str, dict]:
        return self.name.text().strip(), {
            "source": self.source.text().strip(),
            "resolution": [self.width_spin.value(), self.height_spin.value()]}


class RigPage(QtWidgets.QWidget):
    calibrate_requested = QtCore.Signal(str, dict)
    about_requested = QtCore.Signal()

    def __init__(self):
        super().__init__()
        self.cameras: dict[str, dict] = {}
        self.path = rig.default_path()

        title = QtWidgets.QLabel("Camere")
        title.setStyleSheet("font-size:18px;font-weight:bold;")

        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Nome", "Origine", "Risoluzione", "Stato"])
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        # La riga va disegnata unita, senza riquadri sulle singole celle
        self.table.setItemDelegate(RowDelegate(self.table))
        self.table.setShowGrid(False)
        self.table.setStyleSheet(
            "QTableView::item { border: none; padding: 0 8px; }"
            "QTableView::item:selected {"
            f" background: {soft_highlight(self.palette())}; color: palette(text); }}")
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.cellDoubleClicked.connect(lambda *_: self._open())

        def button(text, slot):
            b = QtWidgets.QPushButton(text)
            b.clicked.connect(lambda _: slot())
            return b

        actions = QtWidgets.QHBoxLayout()
        actions.addWidget(button("Aggiungi…", self._add))
        self.edit_btn = button("Modifica…", self._edit)
        self.remove_btn = button("Rimuovi", self._remove)
        self.export_btn = button("Esporta…", self._export)
        self.export_btn.setToolTip("Salva una copia del file delle camere")
        # TODO: calibrazione degli estrinseci del rig
        self.calibrate_btn = QtWidgets.QPushButton("Calibra")
        self.calibrate_btn.setToolTip("Calibrazione degli estrinseci: non ancora disponibile")
        self.calibrate_btn.setEnabled(False)
        actions.addWidget(self.edit_btn)
        actions.addWidget(self.remove_btn)
        actions.addStretch(1)
        actions.addWidget(self.export_btn)
        actions.addWidget(self.calibrate_btn)

        header = QtWidgets.QHBoxLayout()
        header.addWidget(title, 1)
        about = button("?", self.about_requested.emit)
        about.setToolTip("Informazioni su…")
        about.setFixedWidth(32)
        about.setFlat(True)
        header.addWidget(about)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(header)
        layout.addWidget(QtWidgets.QLabel("Doppio clic su una camera per calibrarne gli intrinseci"))
        layout.addWidget(self.table, 1)
        layout.addLayout(actions)

    # ------------------------------------------------------------- Elenco
    def reload(self, select: str | None = None):
        select = select or self.selected()
        try:
            self.cameras = rig.load(self.path)["cameras"]
        except (OSError, ValueError) as exc:
            self.cameras = {}
            self._warn("File delle camere non leggibile", exc)
        self.table.setRowCount(0)
        for row, (name, entry) in enumerate(self.cameras.items()):
            width, height = rig.resolution(entry)
            cells = [name, str(entry.get("source", "")),
                     f"{width}×{height}" if width and height else "auto", rig.status(entry)]
            self.table.insertRow(row)
            for column, text in enumerate(cells):
                self.table.setItem(row, column, QtWidgets.QTableWidgetItem(text))
            self.table.item(row, 3).setToolTip(rig.status_detail(entry))
            if name == select:
                self.table.selectRow(row)
        self._update_buttons()

    def selected(self) -> str | None:
        rows = self.table.selectionModel().selectedRows()
        return self.table.item(rows[0].row(), 0).text() if rows else None

    def _update_buttons(self):
        for b in (self.edit_btn, self.remove_btn):
            b.setEnabled(self.selected() is not None)
        self.export_btn.setEnabled(bool(self.cameras))

    # ------------------------------------------------------------- Azioni
    def _warn(self, title: str, exc: Exception):
        QtWidgets.QMessageBox.warning(self, title, str(exc))

    def _ask(self, title: str, name: str = "", entry: dict | None = None):
        """Apre il dialogo; (nome, dati) oppure None se annullato."""
        dialog = CameraDialog(self, title, set(self.cameras) - {name}, name,
                              entry or {"resolution": [1280, 720]})
        return dialog.values() if dialog.exec() == QtWidgets.QDialog.Accepted else None

    def _add(self):
        values = self._ask("Aggiungi camera")
        if values:
            self._write(*values)

    def _edit(self):
        old = self.selected()
        if old is None:
            return
        values = self._ask("Modifica camera", old, self.cameras[old])
        if values:
            name, changes = values
            self._write(name, {**self.cameras[old], **changes}, old)

    def _write(self, name: str, entry: dict, old: str | None = None):
        try:
            rig.put_camera(self.path, name, entry, old)
        except (OSError, ValueError) as exc:
            self._warn("Salvataggio fallito", exc)
        self.reload(select=name)

    def _remove(self):
        name = self.selected()
        if name is None or QtWidgets.QMessageBox.question(
                self, "Rimuovi camera",
                f"Rimuovere «{name}» dal rig, compresa la sua calibrazione?"
        ) != QtWidgets.QMessageBox.Yes:
            return
        try:
            rig.remove_camera(self.path, name)
        except (OSError, ValueError) as exc:
            self._warn("Rimozione fallita", exc)
        self.reload()

    def _open(self):
        name = self.selected()
        if name is not None:
            self.calibrate_requested.emit(name, dict(self.cameras[name]))

    def _export(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Esporta camere", "cameras.yaml", "YAML (*.yaml *.yml)")
        if not path:
            return
        try:
            rig.save(Path(path), rig.load(self.path))
        except (OSError, ValueError) as exc:
            self._warn("Esportazione fallita", exc)
