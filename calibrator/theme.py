"""Colori del sito Mesh AR (neutri zinc e palette brand di main.css) e logo."""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtSvg, QtWidgets

# primary: brand-400 sul tema scuro, brand-600 sul chiaro, come nel sito
DARK = {"bg": "#18181b", "elevated": "#27272a", "accented": "#3f3f46",
        "text": "#e4e4e7", "highlighted": "#ffffff", "muted": "#9f9fa9",
        "dimmed": "#71717b", "primary": "#46b5d4", "inverted": "#18181b"}
LIGHT = {"bg": "#ffffff", "elevated": "#f4f4f5", "accented": "#e4e4e7",
         "text": "#3f3f46", "highlighted": "#18181b", "muted": "#71717b",
         "dimmed": "#9f9fa9", "primary": "#267d9a", "inverted": "#ffffff"}


def apply(app: QtWidgets.QApplication):
    """Applica la variante chiara o scura secondo il tema di sistema."""
    light = app.styleHints().colorScheme() == QtCore.Qt.ColorScheme.Light
    c = LIGHT if light else DARK
    # Lo stile Windows 11 ignora parte della palette: Fusion la rispetta tutta
    app.setStyle("Fusion")
    palette = QtGui.QPalette()
    roles = {"Window": "bg", "WindowText": "text", "Base": "elevated",
             "AlternateBase": "accented", "Text": "text", "Button": "elevated",
             "ButtonText": "text", "BrightText": "highlighted",
             "PlaceholderText": "dimmed", "ToolTipBase": "elevated",
             "ToolTipText": "text", "Highlight": "primary",
             "HighlightedText": "inverted", "Link": "primary", "Accent": "primary",
             "Mid": "muted"}
    for role, key in roles.items():
        palette.setColor(getattr(QtGui.QPalette, role), QtGui.QColor(c[key]))
    for role in ("WindowText", "Text", "ButtonText"):
        palette.setColor(QtGui.QPalette.Disabled, getattr(QtGui.QPalette, role),
                         QtGui.QColor(c["dimmed"]))
    app.setPalette(palette)
    # Superfici piatte: le sfumature di Fusion altererebbero i colori
    app.setStyleSheet(
        "QPushButton {{ background: {elevated}; border: 1px solid {accented};"
        " border-radius: 4px; padding: 5px 14px; }}"
        "QPushButton:hover {{ background: {accented}; }}"
        "QPushButton:focus, QPushButton:default {{ border-color: {primary}; }}"
        "QPushButton:disabled {{ color: {dimmed}; }}"
        "QPushButton:flat {{ background: transparent; border: none; }}"
        "QHeaderView::section {{ background: {elevated}; border: none;"
        " border-bottom: 1px solid {accented}; padding: 5px; }}".format(**c))


def company_logo(path: str, height: int) -> QtWidgets.QLabel:
    """Il logo Mesh AR, con la scritta del colore del testo corrente."""
    app = QtWidgets.QApplication.instance()
    with open(path, encoding="utf-8") as f:
        svg = f.read().replace("currentColor", app.palette().windowText().color().name())
    renderer = QtSvg.QSvgRenderer(QtCore.QByteArray(svg.encode()))
    size = renderer.defaultSize().scaled(10_000, height, QtCore.Qt.KeepAspectRatio)
    ratio = app.devicePixelRatio()
    pixmap = QtGui.QPixmap(size * ratio)
    pixmap.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    label = QtWidgets.QLabel()
    label.setPixmap(pixmap)
    label.setAccessibleName("Mesh AR")
    return label
