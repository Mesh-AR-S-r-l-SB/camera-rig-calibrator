"""Mesh AR website colours (zinc neutrals and the brand palette of main.css) and logo."""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtSvg, QtWidgets

from ..resources import resource_path

# primary: brand-400 on the dark theme, brand-600 on the light one, as on the website
DARK = {"bg": "#18181b", "elevated": "#27272a", "accented": "#3f3f46",
        "text": "#e4e4e7", "highlighted": "#ffffff", "muted": "#9f9fa9",
        "dimmed": "#71717b", "primary": "#46b5d4", "inverted": "#18181b"}
LIGHT = {"bg": "#ffffff", "elevated": "#f4f4f5", "accented": "#e4e4e7",
         "text": "#3f3f46", "highlighted": "#18181b", "muted": "#71717b",
         "dimmed": "#9f9fa9", "primary": "#267d9a", "inverted": "#ffffff"}


def apply(app: QtWidgets.QApplication):
    """Applies the light or dark variant according to the system theme."""
    light = app.styleHints().colorScheme() == QtCore.Qt.ColorScheme.Light
    c = LIGHT if light else DARK
    # The Windows 11 style ignores part of the palette: Fusion honours all of it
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
    # Flat surfaces: Fusion's gradients would alter the colours
    app.setStyleSheet(
        "QPushButton {{ background: {elevated}; border: 1px solid {accented};"
        " border-radius: 4px; padding: 5px 14px; }}"
        "QPushButton:hover {{ background: {accented}; }}"
        "QPushButton:focus, QPushButton:default {{ border-color: {primary}; }}"
        "QPushButton:disabled {{ color: {dimmed}; }}"
        "QPushButton:flat {{ background: transparent; border: none; }}"
        "QPushButton:flat:hover {{ background: {accented}; }}"
        "QHeaderView::section {{ background: {elevated}; border: none;"
        " border-bottom: 1px solid {accented}; padding: 5px; }}".format(**c))


# Flags as SVG: Windows has no flag emoji
FLAGS = {
    "it": '<path fill="#009246" d="M0 0h20v40H0z"/><path fill="#fff" d="M20 0h20v40H20z"/>'
          '<path fill="#ce2b37" d="M40 0h20v40H40z"/>',
    "en": '<path fill="#012169" d="M0 0h60v40H0z"/>'
          '<path stroke="#fff" stroke-width="8" d="M0 0l60 40M60 0L0 40"/>'
          '<path stroke="#c8102e" stroke-width="3" d="M0 0l60 40M60 0L0 40"/>'
          '<path stroke="#fff" stroke-width="13" d="M30 0v40M0 20h60"/>'
          '<path stroke="#c8102e" stroke-width="8" d="M30 0v40M0 20h60"/>',
}
FLAG_SIZE = QtCore.QSize(24, 16)


def flag(code: str) -> QtGui.QIcon:
    """The flag standing for a language."""
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 40">{FLAGS[code]}</svg>'
    ratio = QtWidgets.QApplication.instance().devicePixelRatio()
    pixmap = QtGui.QPixmap(FLAG_SIZE * ratio)
    pixmap.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(pixmap)
    QtSvg.QSvgRenderer(QtCore.QByteArray(svg.encode())).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return QtGui.QIcon(pixmap)


def company_logo(height: int) -> QtWidgets.QLabel:
    """The Mesh AR logo, with its lettering in the current text colour."""
    app = QtWidgets.QApplication.instance()
    with open(resource_path("mesh-ar.svg"), encoding="utf-8") as f:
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
