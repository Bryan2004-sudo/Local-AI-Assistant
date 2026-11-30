@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto packages
py -3.13 -c "import sys,struct;sys.exit(0 if sys.version_info[:3]>=(3,13,17) and struct.calcsize('P')==8 else 1)" >nul 2>&1
if not errorlevel 1 (
  py -3.13 -m venv .venv
  goto checkvenv
)
if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" (
  "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" -c "import sys,struct;sys.exit(0 if sys.version_info[:3]>=(3,13,17) and struct.calcsize('P')==8 else 1)"
  if not errorlevel 1 goto directpython
)
echo Nova needs 64-bit Python 3.13. Download and install Python 3.13.17 for this Windows user?
choice /C YN /M "Download from python.org and verify SHA-256"
if errorlevel 2 goto failure
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $x=Join-Path $env:TEMP ('nova-python-'+[guid]::NewGuid()+'.exe'); try { Invoke-WebRequest -UseBasicParsing 'https://www.python.org/ftp/python/3.13.17/python-3.13.17-amd64.exe' -OutFile $x; if((Get-FileHash $x -Algorithm SHA256).Hash -ne '5da012101ba2e17113a9a1cd901e9ce1441086f2b7ecb5de06ec94163899a190'){throw 'Checksum mismatch'}; $p=Start-Process $x -ArgumentList '/passive InstallAllUsers=0 PrependPath=0 Include_launcher=0 Include_test=0' -Wait -PassThru; if($p.ExitCode -ne 0){exit 1} } finally {Remove-Item -LiteralPath $x -ErrorAction SilentlyContinue}"
if errorlevel 1 goto failure
:directpython
"%LOCALAPPDATA%\Programs\Python\Python313\python.exe" -m venv .venv
:checkvenv
if not exist ".venv\Scripts\python.exe" goto failure
:packages
echo Download and install the pinned open-source Python libraries from PyPI in Nova's virtual environment.
choice /C YN /M "Install the listed application dependencies"
if errorlevel 2 goto failure
".venv\Scripts\python.exe" -m pip --isolated --disable-pip-version-check install --index-url https://pypi.org/simple --only-binary=:all: --require-hashes -r setup\requirements-bootstrap.txt
if errorlevel 1 goto failure
".venv\Scripts\python.exe" -m pip --isolated --disable-pip-version-check install --index-url https://pypi.org/simple --only-binary=:all: --find-links vendor --require-hashes -r requirements.txt
if errorlevel 1 goto failure
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto failure
".venv\Scripts\python.exe" -c "from jarvis_local.ui.window import Window;from jarvis_local.voice.listener import Listener"
if errorlevel 1 goto failure
".venv\Scripts\python.exe" provision.py
if errorlevel 1 echo Model setup can be retried with Configure models. Planner and other local tools are available.
if /I "%~1"=="installer" exit /b 0
start "" ".venv\Scripts\pythonw.exe" desktop.py
exit /b 0
:failure
echo Setup incomplete. Check the guide and rerun Install.cmd.
pause
exit /b 1
