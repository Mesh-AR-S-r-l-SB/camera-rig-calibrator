# Class diagrams of `calibrator/`

Written by hand: update them when the classes change. Hover a box to read what it does.

An arrow named like an attribute stands for that attribute, which is then not listed in the box.
A reference that an object only passes on to another one is not drawn. Neither are helpers such as
translation, theme and table styling.

`overview.d2` imports the other four. An arrow can be repeated in several files, written the same
way: d2 draws it once. Two different arrows between the same two boxes must be in the same file,
or one replaces the other.

![All classes](overview.svg)

- [Main window and rig page](rig.svg)
- [Calibration page and session](calibration.svg)
- [Computer vision](vision.svg)
- [Files kept between runs](storage.svg)

To render them again, from this folder:

```
for f in overview rig calibration vision storage; do d2 $f.d2 $f.svg; done
```
