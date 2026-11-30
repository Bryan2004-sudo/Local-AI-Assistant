"""Start or verify Nova's dedicated Ollama process on Windows. Commands are fixed."""

import os
import socket
import subprocess
import time
from pathlib import Path


def base():
    return Path(os.environ["LOCALAPPDATA"]) / "JARVIS-Local"


def executable():
    return base() / "ollama-0.40.18" / "ollama.exe"


def environment():
    return {
        **os.environ,
        "OLLAMA_HOST": "127.0.0.1:11434",
        "OLLAMA_NO_CLOUD": "1",
        "OLLAMA_DEBUG": "0",
        "OLLAMA_ORIGINS": "",
        "OLLAMA_NUM_PARALLEL": "1",
        "OLLAMA_MAX_LOADED_MODELS": "1",
        "OLLAMA_MODELS": str(base() / "models"),
    }


def listening():
    try:
        with socket.create_connection(("127.0.0.1", 11434), timeout=0.4):
            return True
    except OSError:
        return False


def verify_owner():
    script = (
        "$ErrorActionPreference='Stop';"
        "$r=@(Get-NetTCPConnection -State Listen -LocalPort 11434);"
        "$e=Join-Path $env:LOCALAPPDATA 'JARVIS-Local\\ollama-0.40.18\\ollama.exe';"
        "if($r.Count -ne 1 -or $r[0].LocalAddress -ne '127.0.0.1' -or "
        "(Get-Process -Id $r[0].OwningProcess).Path -ne $e){exit 1}"
    )
    powershell = (
        Path(os.environ["SystemRoot"])
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-Command", script],
        timeout=12,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def ensure():
    if os.name != "nt":
        return
    if not executable().is_file():
        raise RuntimeError("Install the local engine.")
    if not listening():
        subprocess.Popen(
            [str(executable()), "serve"],
            cwd=executable().parent,
            env=environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        for _ in range(60):
            if listening():
                break
            time.sleep(0.15)
    verify_owner()
