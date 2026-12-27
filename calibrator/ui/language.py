"""Choice of the interface language."""
from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from .. import i18n
from ..storage import settings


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
