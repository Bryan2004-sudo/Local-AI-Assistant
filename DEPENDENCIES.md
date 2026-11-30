# Dependencies and licenses

Python runs from a user-specific virtual environment. The lock pins each selected Windows wheel by SHA-256, including transitive packages. The included srt wheel was built from the upstream MIT source release. The installed distributions retain their own copyright and bundled-library notices. PySide6 Essentials and Addons provide the imported PySide6 modules.

| Python package | Version | License | Use |
|---|---|---|---|
| [altgraph](https://pypi.org/project/altgraph/0.17.5/) | 0.17.5 | MIT | Build |
| [certifi](https://pypi.org/project/certifi/2026.11.20/) | 2026.11.20 | MPL-2.0 | Runtime |
| [cffi](https://pypi.org/project/cffi/2.1.1/) | 2.1.1 | MIT-0 | Runtime |
| [charset-normalizer](https://pypi.org/project/charset-normalizer/3.5.3/) | 3.5.3 | MIT | Runtime |
| [colorama](https://pypi.org/project/colorama/0.4.6/) | 0.4.6 | BSD-3-Clause | Runtime |
| [cryptography](https://pypi.org/project/cryptography/50.0.2/) | 50.0.2 | Apache-2.0 OR BSD-3-Clause | Runtime |
| [defusedxml](https://pypi.org/project/defusedxml/0.7.1/) | 0.7.1 | PSF-2.0 | Runtime |
| [et_xmlfile](https://pypi.org/project/et_xmlfile/2.0.0/) | 2.0.0 | MIT | Runtime |
| [idna](https://pypi.org/project/idna/3.20/) | 3.20 | BSD-3-Clause | Runtime |
| [lxml](https://pypi.org/project/lxml/6.1.3/) | 6.1.3 | BSD-3-Clause; bundled libxml2/libxslt notices | Runtime |
| [openpyxl](https://pypi.org/project/openpyxl/3.1.5/) | 3.1.5 | MIT | Runtime |
| [packaging](https://pypi.org/project/packaging/26.4/) | 26.4 | Apache-2.0 OR BSD-2-Clause | Build |
| [pefile](https://pypi.org/project/pefile/2024.8.26/) | 2024.8.26 | MIT | Build |
| [pillow](https://pypi.org/project/pillow/13.0.0/) | 13.0.0 | MIT-CMU | Runtime |
| [pycparser](https://pypi.org/project/pycparser/3.12/) | 3.12 | BSD-3-Clause | Runtime |
| [pyinstaller](https://pypi.org/project/pyinstaller/6.22.3/) | 6.22.3 | GPL-2.0-or-later with bootloader exception | Build |
| [pyinstaller-hooks-contrib](https://pypi.org/project/pyinstaller-hooks-contrib/2026.10/) | 2026.10 | GPL-2.0-or-later with exception and Apache-2.0 contributions | Build |
| [pypdf](https://pypi.org/project/pypdf/7.2.0/) | 7.2.0 | BSD-3-Clause | Runtime |
| [pypdfium2](https://pypi.org/project/pypdfium2/5.15.2/) | 5.15.2 | BSD-3-Clause / Apache-2.0; PDFium and dependency notices | Runtime |
| [PySide6_Addons](https://pypi.org/project/PySide6_Addons/6.12.0/) | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; module notices apply | Runtime |
| [PySide6_Essentials](https://pypi.org/project/PySide6_Essentials/6.12.0/) | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; module notices apply | Runtime |
| [python-docx](https://pypi.org/project/python-docx/1.2.0/) | 1.2.0 | MIT | Runtime |
| [pywin32-ctypes](https://pypi.org/project/pywin32-ctypes/0.2.3/) | 0.2.3 | BSD-3-Clause | Build |
| [requests](https://pypi.org/project/requests/2.34.2/) | 2.34.2 | Apache-2.0 | Runtime |
| [setuptools](https://pypi.org/project/setuptools/84.2.1/) | 84.2.1 | MIT | Build |
| [shiboken6](https://pypi.org/project/shiboken6/6.12.0/) | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | Runtime |
| [sounddevice](https://pypi.org/project/sounddevice/0.5.6/) | 0.5.6 | MIT | Runtime |
| [srt](https://pypi.org/project/srt/3.5.3/) | 3.5.3 | MIT | Runtime |
| [tqdm](https://pypi.org/project/tqdm/4.70.1/) | 4.70.1 | MPL-2.0 and MIT | Runtime |
| [typing_extensions](https://pypi.org/project/typing_extensions/4.16.0/) | 4.16.0 | PSF-2.0 | Runtime |
| [urllib3](https://pypi.org/project/urllib3/2.8.0/) | 2.8.0 | MIT | Runtime |
| [vosk](https://pypi.org/project/vosk/0.3.45/) | 0.3.45 | Apache-2.0 | Runtime |
| [websockets](https://pypi.org/project/websockets/17.4/) | 17.4 | BSD-3-Clause | Runtime |

CPython uses the PSF license. SQLite is public domain. Ollama uses MIT. Qwen3 1.7B and the Vosk small English 0.15 model use Apache-2.0. Tesseract and its English data use Apache-2.0. Optional LibreOffice uses MPL-2.0. Windows system voices, the OS and drivers are supplied by the user. The NSIS installer compiler uses zlib/libpng with component exceptions. The bundled source uses MIT.

[Ollama](https://github.com/ollama/ollama) · [Qwen](https://huggingface.co/Qwen/Qwen3-1.7B) · [Vosk model license](https://alphacephei.com/vosk/models) · [Qt open-source licensing](https://www.qt.io/licensing/open-source-lgpl-obligations) · [NSIS notices](https://nsis.sourceforge.io/License) · [Audit-tool dependencies and native software notices](setup/DEPENDENCIES.md)

The distributed bootstrap was compiled with the NSIS toolchain supplied by the build-only smol-nsis 0.0.13 package, licensed under Zlib. It is not installed by Nova. The Windows rebuild uses the native NSIS compiler. [smol-nsis release](https://pypi.org/project/smol-nsis/0.0.13/)
