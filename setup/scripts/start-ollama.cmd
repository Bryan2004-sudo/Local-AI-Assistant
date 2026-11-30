@echo off
setlocal DisableDelayedExpansion
set "ENGINE=%LOCALAPPDATA%\JARVIS-Local\ollama-0.40.18\ollama.exe"
if not exist "%ENGINE%" (
  echo Setup incomplete. Install the pinned Ollama CLI using README.md.
  exit /b 1
)
set "OLLAMA_HOST=127.0.0.1:11434"
set "OLLAMA_NO_CLOUD=1"
set "OLLAMA_ORIGINS="
set "OLLAMA_DEBUG=0"
set "OLLAMA_NUM_PARALLEL=1"
set "OLLAMA_MAX_LOADED_MODELS=1"
set "OLLAMA_CONTEXT_LENGTH=2048"
set "OLLAMA_MODELS=%LOCALAPPDATA%\JARVIS-Local\models"
echo Starting local Ollama. Keep this window open. Press Ctrl+C to stop.
"%ENGINE%" serve
exit /b %ERRORLEVEL%
