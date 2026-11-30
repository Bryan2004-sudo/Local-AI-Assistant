"""User-run installer for speech and local inference. The chat process never downloads models."""

import hashlib
import os
from pathlib import Path, PurePosixPath
import stat
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from jarvis_local.brain import engine
from setup.doctor import check_model, MODEL_IDS

ENGINE = (
    "https://github.com/ollama/ollama/releases/download/v0.40.18/ollama-windows-amd64.zip",
    "ca97292ac1e9acc77fcf473bb2741fa6acd12e3798f261b419680068b7cc4c16",
)
SPEECH = (
    "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
    "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498",
)


def install_archive(spec, destination, subdir, marker, limit):
    if (destination / marker).is_file():
        return
    if destination.exists():
        raise ValueError("An incomplete installation already occupies the destination.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        archive = Path(tmp) / "download.zip"
        staging = Path(tmp) / "extract"
        digest = hashlib.sha256()
        with (
            urllib.request.urlopen(spec[0], timeout=90) as response,
            archive.open("xb") as out,
        ):
            total = 0
            for chunk in iter(lambda: response.read(1024 * 1024), b""):
                total += len(chunk)
                if total > limit:
                    raise ValueError("Unexpected download size.")
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != spec[1]:
            raise ValueError("Download checksum differs from the pinned release.")
        with zipfile.ZipFile(archive) as z:
            if sum(m.file_size for m in z.infolist()) > limit * 6:
                raise ValueError("Unexpected extracted size.")
            for entry in z.infolist():
                name = entry.filename
                if (
                    PurePosixPath(name).is_absolute()
                    or ".." in PurePosixPath(name).parts
                    or "\\" in name
                    or ":" in name
                    or stat.S_ISLNK(entry.external_attr >> 16)
                ):
                    raise ValueError("Unexpected archive structure.")
            z.extractall(staging)
        unpacked = staging / subdir
        if not (unpacked / marker).is_file():
            raise ValueError("Unexpected archive layout.")
        unpacked.rename(destination)


def yes(question):
    return input(question + " [y/N] ").strip().lower() == "y"


def main():
    if os.name != "nt":
        return 1
    if yes(
        "Install or verify the local Ollama engine and pull an approved model? Downloads from GitHub and Ollama require several GB of disk space."
    ):
        install_archive(
            ENGINE, engine.executable().parent, ".", "ollama.exe", 2_500_000_000
        )
        opts = list(MODEL_IDS)
        print("Available:", ", ".join(opts))
        model = input("Model [qwen3:1.7b]: ").strip() or "qwen3:1.7b"
        if model not in opts:
            raise ValueError("Choose a listed local model.")
        engine.ensure()
        subprocess.run(
            [str(engine.executable()), "pull", model],
            env=engine.environment(),
            check=True,
        )
        check_model(model, False)
    if yes(
        "Install local English dictation and Hey Nova? Download 40 MB from alphacephei.com."
    ):
        name = "vosk-model-small-en-us-0.15"
        install_archive(
            SPEECH, engine.base() / "voice" / name, name, "am/final.mdl", 60_000_000
        )
    print("Setup choices completed.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Exception, KeyboardInterrupt):
        print(
            "Setup did not finish. Check free space and your connection. Quit a competing Ollama tray app. Run Configure models to retry."
        )
        sys.exit(1)
