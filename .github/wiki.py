"""Writes the code documentation into a clone of the wiki, from the docstrings in calibrator/.

    python .github/wiki.py <wiki folder>

Run by the `wiki` job of .github/workflows/ci.yaml. Pages carrying MARKER belong to this script: they are
rewritten, and removed when their package disappears. Any other page is left alone.
The output holds no dates: it changes only if the documented code changes.
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
PACKAGE = ROOT / "calibrator"
MARKER = "<!-- Generated from the code by .github/wiki.py: do not edit by hand. -->"


def docstring(node) -> str:
    return (ast.get_docstring(node) or "").strip()


def summary(node) -> str:
    """The first paragraph of the docstring, on one line."""
    return " ".join(docstring(node).split("\n\n")[0].split())


def signature(node) -> str:
    if isinstance(node, ast.ClassDef):
        bases = ", ".join(ast.unparse(b) for b in node.bases)
        return f"class {node.name}({bases})" if bases else f"class {node.name}"
    returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    return f"def {node.name}({ast.unparse(node.args)}){returns}"


def public(body):
    """Classes and functions that are part of the interface of a module or class."""
    return [n for n in body
            if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and not n.name.startswith("_")]


def describe(node, level: int) -> list[str]:
    out = [f"{'#' * level} `{node.name}`", "", "```python", signature(node), "```", ""]
    if docstring(node):
        out += [docstring(node), ""]
    if isinstance(node, ast.ClassDef):
        for method in public(node.body):
            out += describe(method, level + 1)
    return out


def modules(folder: Path):
    """(path, syntax tree) of the modules of a package, without the package file itself."""
    for path in sorted(folder.glob("*.py")):
        if path.name != "__init__.py":
            yield path, ast.parse(path.read_text(encoding="utf-8"))


def page(folder: Path, intro: str) -> list[str]:
    out = [intro, ""] if intro else []
    for path, tree in modules(folder):
        out += [f"## {path.name}", "", docstring(tree), ""]
        for node in public(tree.body):
            out += describe(node, 3)
    return out


def build() -> dict[str, list[str]]:
    """{page name: lines}."""
    packages = sorted(p.parent for p in PACKAGE.glob("*/__init__.py"))
    home = ["# Intrinsics Calibrator: code documentation", "",
            "| Module | Content |", "|---|---|"]
    pages = {}
    for folder, name in [(PACKAGE, "Application"), *((p, p.name.title()) for p in packages)]:
        init = ast.parse((folder / "__init__.py").read_text(encoding="utf-8"))
        intro = docstring(init) if folder != PACKAGE else "Modules at the top of `calibrator/`."
        pages[name] = page(folder, intro)
        for path, tree in modules(folder):
            relative = path.relative_to(ROOT).as_posix()
            home.append(f"| [`{relative}`]({name}) | {summary(tree).replace('|', chr(92) + '|')} |")
    sidebar = ["- [Home](Home)"] + [f"- [{name}]({name})" for name in pages]
    return {"Home": home, **pages, "_Sidebar": sidebar}


def main(wiki: str):
    folder = Path(wiki)
    pages = build()
    for old in folder.glob("*.md"):
        if old.stem not in pages and MARKER in old.read_text(encoding="utf-8", errors="replace"):
            old.unlink()
    for name, lines in pages.items():
        text = "\n".join([MARKER, "", *lines]).rstrip() + "\n"
        (folder / f"{name}.md").write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(sys.argv[1])
