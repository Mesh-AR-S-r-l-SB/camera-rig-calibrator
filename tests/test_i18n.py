"""Interface languages: completeness of the Italian translation."""
import ast
import string
from pathlib import Path

from calibrator import i18n
from calibrator.storage import models
from calibrator.vision import samples

SOURCES = Path(__file__).parent.parent / "calibrator"


def interface_strings():
    """Every literal passed to tr(), plus the constants translated where they are shown."""
    found = {*(p.label for p in models.Pattern), *(m.label for m in models.Model),
             *samples.PARAM_NAMES}
    for path in SOURCES.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr"
                    and node.args and isinstance(node.args[0], ast.Constant)):
                found.add(node.args[0].value)
    return found


def fields(text):
    return sorted(f for _, f, _, _ in string.Formatter().parse(text) if f)


def test_every_string_has_italian():
    """Every interface string has an Italian translation with the same placeholders."""
    strings = interface_strings()
    assert not strings - i18n.IT.keys()
    assert all(fields(s) == fields(i18n.IT[s]) for s in strings)


def test_language_switch(monkeypatch):
    """Changing language changes the texts; an unknown language falls back to English."""
    monkeypatch.setattr(i18n, "_language", "en")
    i18n.set_language("it")
    assert i18n.tr("SAVE") == "SALVA"
    i18n.set_language("fr")
    assert i18n.tr("SAVE") == "SAVE"
