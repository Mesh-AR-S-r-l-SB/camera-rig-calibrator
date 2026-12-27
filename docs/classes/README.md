# Class diagrams of `calibrator/`

Written by hand: update them when the code changes. `tests/test_architecture.py` fails if a class, or a
public function, method or field, is missing here or no longer exists; arrows are not checked.
Hover a box to read what it does.

Dependencies go one way, and the same test checks it:

```
app  →  ui  →  intrinsics_session, extrinsics_session  →  session  →  vision, storage  →  models
```

The interface calibrates only through `IntrinsicsSession` and `ExtrinsicsSession`, both a `Session`; besides them, it uses
`storage` for the list of cameras and the settings. `vision` and `storage` do not know each other.

An arrow named like an attribute stands for that attribute, which is then not listed in the box.
No arrows for:

- enums, which appear as the type of an attribute;
- `i18n`, `resources` and `theme`, used wherever there is something to show;
- references that an object only passes on, values it only reads, and what the self-test inspects.

The controls inside a widget, private helpers and the Qt methods that a class overrides are not listed.

`overview.d2` imports the other six. An arrow can be repeated in several files, written the same
way: d2 draws it once. Two different arrows between the same two boxes must be in the same file,
or one replaces the other.

![All classes](overview.svg)

- [Application, main window and rig page](rig.svg)
- [What the two calibrations share](session.svg)
- [Intrinsics page and session](intrinsics.svg)
- [Extrinsic calibration](extrinsics.svg)
- [Computer vision](vision.svg)
- [Files kept between runs and data models](storage.svg)

The CI renders them on pushes to `main` (job `diagrams` of `.github/workflows/ci.yaml`, with the same d2 version
as below: 0.9.0). To do it by hand, from this folder:

```
for f in overview rig session intrinsics extrinsics vision storage; do d2 $f.d2 $f.svg; done
```
