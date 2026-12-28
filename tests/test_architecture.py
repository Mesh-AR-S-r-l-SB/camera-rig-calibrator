"""Architecture: direction of the dependencies, and class diagrams in step with the code."""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
PACKAGE = ROOT / "calibrator"
DIAGRAMS = ROOT / "docs" / "classes"

# What each part may import from the others. Nothing imports `app` but the self-test and the start.
ALLOWED = {
    "__main__": {"app", "selftest"},
    "models": set(),
    "resources": set(),
    "i18n": {"models"},
    "storage": {"models", "i18n"},
    "vision": {"models", "i18n"},
    "session": {"models", "i18n", "storage", "vision"},
    "intrinsics_session": {"models", "i18n", "storage", "vision", "session"},
    "extrinsics_session": {"models", "i18n", "storage", "vision", "session"},
    "ui": {"models", "i18n", "storage", "session", "intrinsics_session", "extrinsics_session",
           "resources"},
    "app": {"i18n", "storage", "intrinsics_session", "extrinsics_session", "ui", "resources"},
}
TREES = {path.relative_to(PACKAGE).with_suffix("").parts: ast.parse(path.read_text(encoding="utf-8"))
         for path in PACKAGE.rglob("*.py") if path.name != "__init__.py"}


def imported_parts(module: tuple, tree) -> set[str]:
    """Top-level parts of the application that a module imports."""
    parts = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level:
            base = module[:len(module) - node.level]
            for alias in node.names:
                parts.add((*base, *(node.module or alias.name).split("."))[0])
    return parts


def test_dependencies_go_one_way():
    """Each part of the application imports only the ones below it: files and computer vision do not know each other, and neither knows the interface."""
    wrong = {(".".join(module), part) for module, tree in TREES.items() if module != ("selftest",)
             for part in imported_parts(module, tree) - ALLOWED[module[0]] - {module[0]}}
    assert not wrong


def test_calibration_logic_has_no_interface_code():
    """Computer vision and the calibration sessions do not use Qt."""
    for module, tree in TREES.items():
        if module[0] in ("vision", "session", "intrinsics_session", "extrinsics_session", "models"):
            assert "PySide6" not in ast.unparse(tree), module


def diagram_boxes() -> dict[str, set[str]]:
    """Members of every box: the listed ones, and the arrows that stand for an attribute."""
    boxes: dict[str, set[str]] = {}
    for path in set(DIAGRAMS.glob("*.d2")) - {DIAGRAMS / "styles.d2", DIAGRAMS / "legend.d2"}:
        names, box = {}, None  # names: from the key of a box to what it represents
        for line in path.read_text(encoding="utf-8").splitlines():
            if found := re.match(r'  (\w+): (?:"(\w+) «module»" )?\{', line):
                module = found[2]
                names[found[1]] = box = f"{module} «module»" if module else found[1]
                boxes.setdefault(box, set())
            elif found := re.match(r'    "?[+-](\w+)', line):
                boxes[box].add(found[1])
            elif found := re.match(r"\w+\.(\w+) <-> [\w.]+: (\w+)", line):
                boxes[names[found[1]]].add(found[2])
    return boxes


def code_members() -> dict[str, tuple[set[str], set[str]]]:
    """For every class and module of functions: the members to draw, and all the existing ones."""
    out = {}
    for module, tree in TREES.items():
        functions = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        if public := {f for f in functions if not f.startswith("_")}:
            out[f"{module[-1]} «module»"] = public, public
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            names = {n.name for n in node.body if isinstance(n, ast.FunctionDef)}
            names |= {n.target.id for n in node.body if isinstance(n, ast.AnnAssign)}
            names |= {t.id for n in node.body if isinstance(n, ast.Assign) for t in n.targets}
            attributes = {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)
                          and isinstance(n.ctx, ast.Store) and ast.unparse(n.value) == "self"}
            # Names in camelCase are the ones of Qt: methods it calls, not part of our interface
            drawn = {n for n in names if not n.startswith("_") and (n.islower() or n.isupper())}
            out[node.name] = drawn, names | attributes
    return out


def test_diagrams_cover_all_the_code():
    """Every class and every public function, method and field of the code is in the class diagrams, which show nothing that no longer exists."""
    boxes = diagram_boxes()
    code = code_members()
    missing = {f"{name}.{m}" for name, (drawn, _) in code.items()
               for m in drawn - boxes.get(name, set())} | code.keys() - boxes.keys()
    assert not missing, "not in docs/classes"
    obsolete = {f"{name}.{m}" for name, (_, existing) in code.items()
                for m in boxes[name] - existing} | boxes.keys() - code.keys()
    assert not obsolete, "only in docs/classes"
