@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" -m pip --disable-pip-version-check install --only-binary=:all: --find-links vendor --require-hashes -r requirements-build.txt || exit /b 1
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --windowed --onedir --name Nova --collect-binaries vosk --collect-data docx --collect-all pypdfium2_raw --collect-all _sounddevice_data desktop.py || exit /b 1
makensis packaging\frozen.nsi || exit /b 1
