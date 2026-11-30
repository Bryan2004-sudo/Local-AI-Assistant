# Software and licenses

| Component | Selected version or ID | License and source |
|---|---|---|
| CPython and its standard library | Windows x64 3.13.17, including `venv`, `http.client`, `json`, `argparse`, and `unittest` | PSF License v2 with component notices. The Windows release supplies an SPDX bill of materials. [License and notices](https://docs.python.org/3/license.html) · [Release and SBOM](https://www.python.org/downloads/release/python-31317/) |
| Ollama engine and CLI | 0.40.18, Windows x64 standalone archive | MIT for the Ollama project. The official binary distribution has additional third-party notices, including optional graphics components. The fixed inference test requests CPU execution. [Source license](https://github.com/ollama/ollama/blob/main/LICENSE) · [Release](https://github.com/ollama/ollama/releases/tag/v0.40.18) |
| Qwen3 model weights | Recommended `qwen3:1.7b` ID `8f68893c685c`. Other accepted tags and release IDs are in `doctor.py`. | Apache-2.0. The short ID detects changes to the published tag. Ollama checks layer content digests during download. The ID check alone does not authenticate the server. [Model license](https://huggingface.co/Qwen/Qwen3-1.7B) · [Official tags](https://ollama.com/library/qwen3/tags) |
| LibreOffice, optional manual conversion | WinGet `26.8.3.1`, application series `26.8.3` | MPL-2.0 with separately licensed included components. [Distribution licenses](https://www.libreoffice.org/licenses/) · [Windows installer manifest and host prerequisites](https://github.com/microsoft/winget-pkgs/blob/master/manifests/t/TheDocumentFoundation/LibreOffice/26.8.3.1/TheDocumentFoundation.LibreOffice.installer.yaml) |
| Tesseract engine | MSYS2 UCRT64 `5.5.4-1` | Apache-2.0. [Source license](https://github.com/tesseract-ocr/tesseract) · [Native package and dependencies](https://packages.msys2.org/packages/mingw-w64-ucrt-x86_64-tesseract-ocr) |
| English trained data | MSYS2 UCRT64 `4.1.0-3` | Apache-2.0. [Packaged license and checksum](https://packages.msys2.org/packages/mingw-w64-ucrt-x86_64-tesseract-data-eng) |
| MSYS2 installer and package environment | Dated x64 installer `2026-11-20`, then maintained system packages | A distribution of separately licensed open-source components. Its pacman package manager is GPL-2.0-or-later. `pacman -Qi` reports the exact names, versions and licenses of every native package actually installed. [MSYS2](https://www.msys2.org/) · [pacman license](https://packages.msys2.org/packages/pacman) |

Windows, PowerShell, WinGet, system redistributables and any existing Radeon driver are host components under their own licenses. Existing Microsoft Word is optional and has its own license. No Word automation or commercial Office libraries are required.

## Python development environment

Each row below is pinned. The files allow SHA-256 hashes from the corresponding non-yanked binary wheel releases. The project uses pip as its installer and pip-audit as a development tool. Every other row belongs to that tool's dependency tree. The bootstrap lock covers pip, and the audit lock includes that same lock. Upstream distributions that vendor other software retain their own bundled license notices, including pip's `_vendor/vendor.txt` and its distribution's licenses directory.

| Package and upstream release | Version | License |
|---|---|---|
| [boolean-py](https://pypi.org/project/boolean-py/5.0/) | 5.0 | BSD-2-Clause |
| [cachecontrol](https://pypi.org/project/cachecontrol/0.15.0/) | 0.15.0 | Apache-2.0 |
| [certifi](https://pypi.org/project/certifi/2026.11.20/) | 2026.11.20 | MPL-2.0 |
| [charset-normalizer](https://pypi.org/project/charset-normalizer/3.5.3/) | 3.5.3 | MIT |
| [cyclonedx-python-lib](https://pypi.org/project/cyclonedx-python-lib/11.12.0/) | 11.12.0 | Apache-2.0 |
| [defusedxml](https://pypi.org/project/defusedxml/0.7.1/) | 0.7.1 | PSF-2.0 |
| [filelock](https://pypi.org/project/filelock/4.3.1/) | 4.3.1 | MIT |
| [idna](https://pypi.org/project/idna/3.20/) | 3.20 | BSD-3-Clause |
| [license-expression](https://pypi.org/project/license-expression/30.4.4/) | 30.4.4 | Apache-2.0 |
| [markdown-it-py](https://pypi.org/project/markdown-it-py/4.3.0/) | 4.3.0 | MIT |
| [mdurl](https://pypi.org/project/mdurl/0.1.2/) | 0.1.2 | MIT |
| [msgpack](https://pypi.org/project/msgpack/1.2.4/) | 1.2.4 | Apache-2.0 |
| [packageurl-python](https://pypi.org/project/packageurl-python/0.17.6/) | 0.17.6 | MIT |
| [packaging](https://pypi.org/project/packaging/26.4/) | 26.4 | Apache-2.0 OR BSD-2-Clause |
| [pip](https://pypi.org/project/pip/26.3/) | 26.3 | MIT |
| [pip-api](https://pypi.org/project/pip-api/0.0.35/) | 0.0.35 | Apache-2.0 |
| [pip-audit](https://pypi.org/project/pip-audit/2.10.1/) | 2.10.1 | Apache-2.0 |
| [pip-requirements-parser](https://pypi.org/project/pip-requirements-parser/32.0.1/) | 32.0.1 | MIT |
| [platformdirs](https://pypi.org/project/platformdirs/4.14.8/) | 4.14.8 | MIT |
| [py-serializable](https://pypi.org/project/py-serializable/2.2.0/) | 2.2.0 | Apache-2.0 |
| [pygments](https://pypi.org/project/pygments/2.21.0/) | 2.21.0 | BSD-2-Clause |
| [pyparsing](https://pypi.org/project/pyparsing/3.3.3/) | 3.3.3 | MIT |
| [requests](https://pypi.org/project/requests/2.34.2/) | 2.34.2 | Apache-2.0 |
| [rich](https://pypi.org/project/rich/15.0.0/) | 15.0.0 | MIT |
| [sortedcontainers](https://pypi.org/project/sortedcontainers/2.4.0/) | 2.4.0 | Apache-2.0 |
| [tomli](https://pypi.org/project/tomli/2.5.0/) | 2.5.0 | MIT |
| [tomli-w](https://pypi.org/project/tomli-w/1.2.0/) | 1.2.0 | MIT |
| [typing-extensions](https://pypi.org/project/typing-extensions/4.16.0/) | 4.16.0 | PSF-2.0 (Python 3.11–3.12 only) |
| [urllib3](https://pypi.org/project/urllib3/2.8.0/) | 2.8.0 | MIT |

The conditional `typing-extensions` wheel is needed by this lock under Python 3.11 and 3.12. The README uses Python 3.13. Language models, native executables and operating system components are outside pip-audit's coverage. Recheck their upstream releases when advancing the baseline.

## Verification on 26 November 2026

The runtime environment and developer environment were audited separately with pip-audit 2.10.1 against PyPI. The application has zero third-party runtime dependencies. Its pinned pip bootstrap and all 29 installed distributions in the Python 3.12 audit environment returned no known vulnerabilities at the time of the check. The development count includes pip and the conditional typing-extensions dependency. The Python 3.13 audit environment contained 28 distributions and also passed its audit. The Windows x64 CPython 3.13 wheel download passed pip's hash checks. A fresh audit is still appropriate on the destination machine because advisories can change.

The offline tests ran on Linux with Python 3.12 and 3.13 and used a loopback stand-in for Ollama. Actual Windows installer execution, model loading, response latency and offline inference on the 8 GB laptop are local acceptance checks in the README.
