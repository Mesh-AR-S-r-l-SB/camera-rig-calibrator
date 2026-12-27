# Componenti di terze parti

L'eseguibile di IntrinsicsCalibrator include i componenti seguenti, ciascuno con la propria licenza.
La licenza Apache 2.0 del progetto (file LICENSE) non si applica a questi componenti.

| Componente | Licenza | Testo | Sorgenti |
|---|---|---|---|
| Qt 6 (Core, Gui, Widgets, Svg e relativi plugin) | LGPL-3.0 | LGPL-3.0.txt, GPL-3.0.txt | https://download.qt.io/official_releases/qt/ |
| PySide6 e Shiboken6 | LGPL-3.0 | LGPL-3.0.txt, GPL-3.0.txt | https://code.qt.io/cgit/pyside/pyside-setup.git/ |
| FFmpeg (incluso in opencv-python) | LGPL-2.1 | LGPL-2.1.txt, opencv-LICENSE-3RD-PARTY.txt | https://github.com/opencv/opencv_3rdparty |
| OpenCV | Apache-2.0 | opencv-LICENSE-3RD-PARTY.txt | https://github.com/opencv/opencv |
| opencv-python | MIT | opencv-LICENSE.txt | https://github.com/opencv/opencv-python |
| NumPy (con OpenBLAS e librerie incluse) | BSD-3-Clause e altre | numpy-LICENSE.txt | https://github.com/numpy/numpy |
| PyYAML | MIT | pyyaml-LICENSE.txt | https://github.com/yaml/pyyaml |
| Python e librerie incluse | PSF-2.0 e altre | python-LICENSE.txt | https://www.python.org/downloads/source/ |
| Componenti interni a Qt (libjpeg-turbo, libpng, libtiff, libwebp, FreeType, HarfBuzz, PCRE2, zlib e altri) | BSD, MIT, IJG, FTL e altre | qt-third-party-LICENSES.txt | https://doc.qt.io/qt-6/licenses-used-in-qt.html |
| Mesa llvmpipe (`opengl32sw.dll`) | MIT e altre | mesa-LICENSE.txt | https://gitlab.freedesktop.org/mesa/mesa |
| LLVM (incluso in `opengl32sw.dll`) | Apache-2.0 con eccezione LLVM | llvm-LICENSE.txt | https://github.com/llvm/llvm-project |
| OpenSSL (incluso in Python) | Apache-2.0 | LICENSE (testo Apache 2.0) | https://github.com/openssl/openssl |
| libffi, bzip2 (inclusi in Python) | MIT, licenza bzip2 | python-LICENSE.txt | https://github.com/python/cpython-source-deps |
| Expat (incluso in Python) | MIT | expat-LICENSE.txt | https://github.com/libexpat/libexpat |
| XZ / liblzma (incluso in Python) | 0BSD e pubblico dominio | xz-LICENSE.txt | https://github.com/tukaani-project/xz |
| libmpdec (incluso in Python) | BSD-2-Clause | mpdecimal-LICENSE.txt | https://www.bytereef.org/mpdecimal/ |
| Runtime Microsoft Visual C++ e Universal CRT | Microsoft Distributable Code | python-LICENSE.txt (condizioni aggiuntive per Windows) | https://learn.microsoft.com/visualstudio/releases/2022/redistribution |
| PyInstaller (bootloader) | GPL-2.0 con eccezione per il bootloader | https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt | https://github.com/pyinstaller/pyinstaller |

Le versioni esatte sono elencate in VERSIONS.txt, generato durante la build.

## Dichiarazioni richieste

- This software is based in part on the work of the Independent JPEG Group.
- Portions of this software are copyright © The FreeType Project (https://www.freetype.org). All rights reserved.

## Sostituire le librerie LGPL

Qt, PySide6 e FFmpeg sono librerie dinamiche. Per usarne versioni modificate, scaricare i sorgenti
del progetto, installare le librerie desiderate nell'ambiente Python e ricostruire l'eseguibile con
`pyinstaller IntrinsicsCalibrator.spec` (vedi README).
