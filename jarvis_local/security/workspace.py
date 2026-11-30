"""Constrain document access to regular, top-level files in one chosen folder."""

import contextlib
import ctypes
import os
import re
import stat
import uuid
from ctypes import wintypes
from pathlib import Path, PureWindowsPath

MAX_FILE = 12 * 1024 * 1024
MAX_BACKUP = 48 * 1024 * 1024
DOCUMENTS = {".docx", ".pdf", ".txt", ".md", ".pptx", ".xlsx"}
IMAGES = {".png", ".jpg", ".jpeg", ".bmp"}
OUTPUTS = {".docx", ".pdf", ".md", ".novabackup"}


def filename(value):
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 180
        or value.startswith(".")
        or value.rstrip(". ") != value
        or any(ord(c) < 32 or c in '<>:"/\\|?*' for c in value)
        or PureWindowsPath(value).is_reserved()
        or re.match(
            r"(?i)^(?:CON|PRN|AUX|NUL|CLOCK\$|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])(?:\s*\.|$)",
            value,
        )
    ):
        raise ValueError("Choose a filename directly inside your workspace.")
    return value


def regular_folder(path):
    attrs = path.lstat()
    return (
        stat.S_ISDIR(attrs.st_mode)
        and not getattr(attrs, "st_file_attributes", 0) & 0x400
    )


def validate(folder):
    if not folder:
        raise ValueError("Choose a document workspace.")
    path = Path(folder)
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Choose an absolute local folder.")
    if path == Path(path.anchor) or path == Path.home() or path in Path.home().parents:
        raise ValueError("Choose a dedicated document folder.")
    if os.name == "nt":
        if (
            str(path).startswith("\\\\")
            or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) != 3
        ):
            raise ValueError("Choose a fixed local drive.")
        roots = [
            Path(os.environ[k])
            for k in (
                "SystemRoot",
                "ProgramFiles",
                "ProgramFiles(x86)",
                "ProgramData",
                "APPDATA",
                "LOCALAPPDATA",
            )
            if os.environ.get(k)
        ]
        roots += [
            Path(path.anchor) / k
            for k in (
                "System Volume Information",
                "Recovery",
                "$Recycle.Bin",
                "WindowsApps",
                "Boot",
                "PerfLogs",
            )
        ]
    else:
        roots = [
            Path(s)
            for s in (
                "/etc",
                "/usr",
                "/var",
                "/bin",
                "/boot",
                "/dev",
                "/lib",
                "/proc",
                "/root",
                "/run",
                "/sys",
                "/opt",
                "/sbin",
                "/System",
                "/Library",
            )
        ]
    if any(path.is_relative_to(root) for root in roots) or any(
        part.startswith(".") for part in path.parts[1:]
    ):
        raise ValueError("Choose a personal document folder.")
    if any(not regular_folder(p) for p in (*reversed(path.parents), path)):
        raise ValueError("Links and reparse points are outside the workspace policy.")
    return path


def _win_open(path, directory):
    import msvcrt

    api = ctypes.WinDLL("kernel32", use_last_error=True)
    fn = api.CreateFileW
    fn.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    fn.restype = wintypes.HANDLE
    flags = 0x00200000 | (0x02000000 if directory else 0)
    handle = fn(str(path), 0x80 if directory else 0x80000000, 1, None, 3, flags, None)
    if handle == ctypes.c_void_p(-1).value:
        raise OSError("Windows could not lock the requested path.")
    close = api.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    try:
        info = (ctypes.c_uint32 * 13)()
        info_fn = api.GetFileInformationByHandle
        info_fn.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        if (
            not info_fn(handle, ctypes.byref(info))
            or info[0] & 0x400
            or bool(info[0] & 0x10) != directory
        ):
            raise ValueError("Unexpected file or folder type.")
        if directory:
            return lambda: close(handle)
        if info[10] != 1:
            raise ValueError("Linked files are unavailable.")
        return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        close(handle)
        raise


@contextlib.contextmanager
def pinned(folder):
    root = validate(folder)
    with contextlib.ExitStack() as stack:
        if os.name == "nt":
            for path in (*reversed(root.parents), root):
                stack.callback(_win_open(path, True))
            yield root, None
        else:
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            fd = os.open(root.anchor, flags)
            stack.callback(os.close, fd)
            for part in root.parts[1:]:
                fd = os.open(part, flags, dir_fd=fd)
                stack.callback(os.close, fd)
            yield root, fd


def snapshot(folder, name, extensions=None):
    name = filename(name)
    ext = Path(name).suffix.lower()
    if ext not in (DOCUMENTS if extensions is None else extensions):
        raise ValueError("This operation does not support that file type.")
    limit = MAX_BACKUP if ext == ".novabackup" else MAX_FILE
    with pinned(folder) as (root, fd):
        if os.name == "nt":
            opened = _win_open(root / name, False)
        else:
            opened = os.open(
                name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd
            )
        with os.fdopen(opened, "rb") as f:
            attrs = os.fstat(f.fileno())
            if (
                not stat.S_ISREG(attrs.st_mode)
                or (os.name != "nt" and attrs.st_nlink != 1)
                or attrs.st_size > limit
            ):
                raise ValueError(
                    "Choose a regular, unlinked file within the size limit."
                )
            data = f.read(limit + 1)
            if len(data) > limit:
                raise ValueError("File is too large.")
            return data


def enumerate_files(folder, allowed=DOCUMENTS):
    with pinned(folder) as (root, fd):
        names = []
        with os.scandir(root if fd is None else fd) as entries:
            for i, entry in enumerate(entries):
                if i >= 2000:
                    break
                if Path(entry.name).suffix.lower() not in allowed:
                    continue
                try:
                    filename(entry.name)
                    attr = (
                        os.stat(root / entry.name, follow_symlinks=False)
                        if os.name == "nt"
                        else entry.stat(follow_symlinks=False)
                    )
                    if (
                        stat.S_ISREG(attr.st_mode)
                        and attr.st_nlink == 1
                        and not getattr(attr, "st_file_attributes", 0) & 0x400
                    ):
                        names.append(entry.name)
                except (OSError, ValueError):
                    continue
    return sorted(names, key=str.casefold)


def output_name(suffix):
    if suffix not in OUTPUTS:
        raise ValueError("Unsupported output format.")
    return "Nova-" + uuid.uuid4().hex[:16] + suffix


def new_copy(folder, name, data):
    if not re.fullmatch(r"Nova-[a-f0-9]{16}\.(docx|pdf|md|novabackup)", name):
        raise ValueError("Output name was not issued by Nova.")
    limit = MAX_BACKUP if name.endswith(".novabackup") else MAX_FILE
    if not data or len(data) > limit:
        raise ValueError("The output is empty or too large.")
    stage = ".nova-" + uuid.uuid4().hex + ".tmp"
    with pinned(folder) as (root, fd):
        tmp = root / stage if fd is None else stage
        dest = root / name if fd is None else name
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        out = os.open(tmp, flags, 0o600, dir_fd=fd)
        try:
            with os.fdopen(out, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            if os.name == "nt":
                os.rename(tmp, dest)  # Windows rejects an existing destination.
            else:
                os.link(tmp, dest, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        finally:
            try:
                os.unlink(tmp, dir_fd=fd)
            except FileNotFoundError:
                pass
    return name
