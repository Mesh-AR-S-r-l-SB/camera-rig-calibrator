# Third-party components

The CameraRigCalibrator executable includes the following components, each under its own licence.
The project's Apache 2.0 licence (LICENSE file) does not apply to these components.

| Component | Licence | Text | Source |
|---|---|---|---|
| Qt 6 (Core, Gui, Widgets, Svg and their plugins) | LGPL-3.0 | LGPL-3.0.txt, GPL-3.0.txt | https://download.qt.io/official_releases/qt/ |
| PySide6 and Shiboken6 | LGPL-3.0 | LGPL-3.0.txt, GPL-3.0.txt | https://code.qt.io/cgit/pyside/pyside-setup.git/ |
| FFmpeg (bundled in opencv-contrib-python) | LGPL-2.1 | LGPL-2.1.txt, opencv-LICENSE-3RD-PARTY.txt | https://github.com/opencv/opencv_3rdparty |
| OpenCV, with the contrib modules | Apache-2.0 | opencv-LICENSE-3RD-PARTY.txt | https://github.com/opencv/opencv |
| opencv-contrib-python | MIT | opencv-LICENSE.txt | https://github.com/opencv/opencv-python |
| NumPy (with OpenBLAS and bundled libraries) | BSD-3-Clause and others | numpy-LICENSE.txt | https://github.com/numpy/numpy |
| PyYAML | MIT | pyyaml-LICENSE.txt | https://github.com/yaml/pyyaml |
| Python and bundled libraries | PSF-2.0 and others | python-LICENSE.txt | https://www.python.org/downloads/source/ |
| Components inside Qt (libjpeg-turbo, libpng, libtiff, libwebp, FreeType, HarfBuzz, PCRE2, zlib and others) | BSD, MIT, IJG, FTL and others | qt-third-party-LICENSES.txt | https://doc.qt.io/qt-6/licenses-used-in-qt.html |
| Mesa llvmpipe (`opengl32sw.dll`) | MIT and others | mesa-LICENSE.txt | https://gitlab.freedesktop.org/mesa/mesa |
| LLVM (bundled in `opengl32sw.dll`) | Apache-2.0 with LLVM exception | llvm-LICENSE.txt | https://github.com/llvm/llvm-project |
| OpenSSL (bundled in Python) | Apache-2.0 | LICENSE (Apache 2.0 text) | https://github.com/openssl/openssl |
| libffi, bzip2 (bundled in Python) | MIT, bzip2 licence | python-LICENSE.txt | https://github.com/python/cpython-source-deps |
| Expat (bundled in Python) | MIT | expat-LICENSE.txt | https://github.com/libexpat/libexpat |
| XZ / liblzma (bundled in Python) | 0BSD and public domain | xz-LICENSE.txt | https://github.com/tukaani-project/xz |
| libmpdec (bundled in Python) | BSD-2-Clause | mpdecimal-LICENSE.txt | https://www.bytereef.org/mpdecimal/ |
| Microsoft Visual C++ Runtime and Universal CRT | Microsoft Distributable Code | python-LICENSE.txt (additional conditions for Windows) | https://learn.microsoft.com/visualstudio/releases/2022/redistribution |
| PyInstaller (bootloader) | GPL-2.0 with bootloader exception | https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt | https://github.com/pyinstaller/pyinstaller |

Exact versions are listed in VERSIONS.txt, generated during the build.

## Required notices

- This software is based in part on the work of the Independent JPEG Group.
- Portions of this software are copyright © The FreeType Project (https://www.freetype.org). All rights reserved.

## Replacing the LGPL libraries

Qt, PySide6 and FFmpeg are dynamic libraries. To use modified versions, download the project
sources, install the libraries you want in the Python environment and rebuild the executable with
`pyinstaller CameraRigCalibrator.spec` (see the README).
