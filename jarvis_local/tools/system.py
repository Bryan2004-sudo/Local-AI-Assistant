"""User-initiated, fixed OS integrations. Only literal trusted executables are launched."""

import os
import subprocess
import sys
from pathlib import Path
from email.parser import BytesParser
from email.policy import default
from jarvis_local.security import workspace

APPS = {"Calculator": "calc.exe", "Notepad": "notepad.exe"}


def open_app(name):
    if os.name != "nt" or name not in APPS:
        raise ValueError("Choose an approved Windows app.")
    program = Path(os.environ["SystemRoot"]) / "System32" / APPS[name]
    subprocess.Popen([str(program)], shell=False, close_fds=True)


def startup(enabled):
    if os.name != "nt":
        raise ValueError("Windows only.")
    import winreg

    if getattr(sys, "frozen", False):
        cmd = [sys.executable]
    else:
        cmd = [
            sys.executable.replace("python.exe", "pythonw.exe"),
            str(Path(__file__).resolve().parents[2] / "desktop.py"),
        ]
    key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as handle:
        if enabled:
            winreg.SetValueEx(
                handle,
                "JarvisLocalNova",
                0,
                winreg.REG_SZ,
                subprocess.list2cmdline(cmd),
            )
        else:
            try:
                winreg.DeleteValue(handle, "JarvisLocalNova")
            except FileNotFoundError:
                pass


def hiring(folder):
    matches = []
    for name in workspace.enumerate_files(folder, {".eml"})[:60]:
        try:
            data = workspace.snapshot(folder, name, {".eml"})
            msg = BytesParser(policy=default).parsebytes(
                data[:128000], headersonly=True
            )
            subject = str(msg.get("subject", ""))
            if any(
                s in subject.casefold()
                for s in (
                    "hiring",
                    "vacancy",
                    "job opening",
                    "recruiting",
                    "career opportunity",
                )
            ):
                matches.append((name, subject[:150]))
        except (ValueError, OSError):
            continue
    return matches
