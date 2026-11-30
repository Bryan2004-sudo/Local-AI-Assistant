# Install the document tools on Windows 11 x64

Nova uses Tesseract for OCR. Its built-in Word-to-PDF export preserves ordinary text, headings and tables. For a layout-sensitive document, you can open the approved output copy in your installed Word or optionally LibreOffice and export to PDF there.

**LibreOffice.** The x64 WinGet manifest pins the package version and its installer digest. Accept the installer prompts if Windows requests them. Check the version using the full path. [Release manifest](https://github.com/microsoft/winget-pkgs/blob/master/manifests/t/TheDocumentFoundation/LibreOffice/26.8.3.1/TheDocumentFoundation.LibreOffice.installer.yaml)

```powershell
winget install --source winget --id TheDocumentFoundation.LibreOffice --exact --version 26.8.3.1
& "$env:ProgramFiles\LibreOffice\program\soffice.com" --version
```

**Tesseract.** Use the patched 5.5.4 Windows build from MSYS2 UCRT64. The upstream release fixed 17 security advisories. If MSYS2 is already installed, go straight to its terminal. Otherwise download the dated `msys2-x86_64-20261120.exe` from the official release, verify the release asset digest as below, and keep the default `C:\msys64` location in the installer. [Upstream fixes](https://github.com/tesseract-ocr/tesseract/releases/tag/5.5.4) · [MSYS2 release](https://github.com/msys2/msys2-installer/releases/tag/2026-11-20) · [Windows package](https://packages.msys2.org/packages/mingw-w64-ucrt-x86_64-tesseract-ocr)

```powershell
$ErrorActionPreference = 'Stop'
$name = 'msys2-x86_64-20261120.exe'
$release = Invoke-RestMethod -Uri 'https://api.github.com/repos/msys2/msys2-installer/releases/tags/2026-11-20'
$asset = @($release.assets | Where-Object name -eq $name)
if ($asset.Count -ne 1 -or $asset[0].digest -notmatch '^sha256:[a-f0-9]{64}$') { throw 'Cannot confirm the MSYS2 release digest.' }
$setup = Join-Path $env:TEMP ("jarvis-msys2-" + [guid]::NewGuid() + '.exe')
Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/msys2/msys2-installer/releases/download/2026-11-20/$name" -OutFile $setup
if ('sha256:' + (Get-FileHash -Algorithm SHA256 -LiteralPath $setup).Hash -ne $asset[0].digest) { throw 'MSYS2 checksum mismatch.' }
Start-Process -FilePath $setup -Wait
```

Open **MSYS2 UCRT64** from Start. Run the update first. If it asks to close the terminal, reopen the same UCRT64 terminal and repeat the first command to finish updating. Run the second command to install the OCR engine and just the English language data. Pacman verifies package signatures. [MSYS2 update procedure](https://www.msys2.org/docs/updating/) · [English language data](https://packages.msys2.org/packages/mingw-w64-ucrt-x86_64-tesseract-data-eng)

```bash
pacman -Syu
pacman -S --needed 'mingw-w64-ucrt-x86_64-tesseract-ocr=5.5.4-1' 'mingw-w64-ucrt-x86_64-tesseract-data-eng=4.1.0-3'
```

Back in **PowerShell**, confirm the engine and data are both present.

```powershell
& 'C:\msys64\ucrt64\bin\tesseract.exe' --version
& 'C:\msys64\ucrt64\bin\tesseract.exe' --tessdata-dir 'C:\msys64\ucrt64\share\tessdata' --list-langs
```

