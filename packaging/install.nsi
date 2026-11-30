Unicode True
Name "Nova (JARVIS-Local)"
OutFile "Nova-Setup-x64.exe"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\JarvisLocalNova"
ShowInstDetails show
Page instfiles
Section
  MessageBox MB_OKCANCEL|MB_ICONINFORMATION "Install Nova into your user profile? A console will ask before downloading Python, libraries, Ollama or speech models." IDOK +2
  Abort
  SetOutPath "$INSTDIR"
  File /r /x __pycache__ /x "*.pyc" /x .venv /x "Nova-Setup-x64.exe" /x build /x dist /x "*.spec" "..\*.*"
  ExecWait '"$SYSDIR\cmd.exe" /D /C ""$INSTDIR\Install.cmd" installer"' $0
  StrCmp $0 "0" ready
  MessageBox MB_ICONEXCLAMATION "Setup did not finish. Open Install.cmd in the installation folder to retry."
  SetErrorLevel 1
  Abort
  ready:
  CreateDirectory "$SMPROGRAMS\JARVIS-Local"
  CreateShortcut "$SMPROGRAMS\JARVIS-Local\Nova.lnk" "$INSTDIR\.venv\Scripts\pythonw.exe" '"$INSTDIR\desktop.py"'
  CreateShortcut "$SMPROGRAMS\JARVIS-Local\Configure models.lnk" "$INSTDIR\Configure-models.cmd"
  CreateShortcut "$SMPROGRAMS\JARVIS-Local\Setup guide.lnk" "$INSTDIR\README.md"
  MessageBox MB_YESNO "Nova is installed. Open it now?" IDNO +2
  Exec '"$INSTDIR\.venv\Scripts\pythonw.exe" "$INSTDIR\desktop.py"'
SectionEnd
