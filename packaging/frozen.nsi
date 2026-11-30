Unicode True
Name "Nova Offline Desktop"
OutFile "Nova-Desktop-x64.exe"
InstallDir "$LOCALAPPDATA\Programs\NovaFrozen"
RequestExecutionLevel user
Page instfiles
Section
  SetOutPath "$INSTDIR"
  File /r "..\dist\Nova\*.*"
  CreateShortcut "$SMPROGRAMS\Nova Desktop.lnk" "$INSTDIR\Nova.exe"
SectionEnd
