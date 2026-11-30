"""Run a bounded document operation in a fresh process. Replies are inert bytes or JSON."""

import ctypes
import json
import multiprocessing
import os

MAX_RESULT = 16 * 1024 * 1024
MAX_INPUT = 30 * 1024 * 1024
OPERATIONS = {
    "text",
    "paragraphs",
    "word",
    "edit_word",
    "pdf",
    "ocr",
    "text_pdf",
    "word_pdf",
    "pdf_to_text",
}


def limit_memory():
    limit = 768 * 1024 * 1024
    if os.name != "nt":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        resource.setrlimit(resource.RLIMIT_CPU, (40, 45))
        return
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [
            ("process_time", ctypes.c_int64),
            ("job_time", ctypes.c_int64),
            ("flags", wintypes.DWORD),
            ("min_ws", ctypes.c_size_t),
            ("max_ws", ctypes.c_size_t),
            ("active", wintypes.DWORD),
            ("affinity", ctypes.c_size_t),
            ("priority", wintypes.DWORD),
            ("scheduling", wintypes.DWORD),
        ]

    class Extended(ctypes.Structure):
        _fields_ = [
            ("basic", Basic),
            ("io", ctypes.c_uint64 * 6),
            ("process_limit", ctypes.c_size_t),
            ("job_limit", ctypes.c_size_t),
            ("peak_process", ctypes.c_size_t),
            ("peak_job", ctypes.c_size_t),
        ]

    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    api.CreateJobObjectW.restype = wintypes.HANDLE
    api.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    api.GetCurrentProcess.restype = wintypes.HANDLE
    api.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = api.CreateJobObjectW(None, None)
    info = Extended()
    info.basic.flags = (
        0x200 | 0x2000
    )  # Job memory limit, terminate descendants on last handle close.
    info.job_limit = limit
    if (
        not job
        or not api.SetInformationJobObject(
            job, 9, ctypes.byref(info), ctypes.sizeof(info)
        )
        or not api.AssignProcessToJobObject(job, api.GetCurrentProcess())
    ):
        raise RuntimeError("Document worker limits unavailable")
    # Keeping the job handle alive until process exit also covers its OCR child.


def _worker(channel, name, args):
    try:
        limit_memory()
        os.environ["OPENBLAS_NUM_THREADS"] = "1"
        # Libraries may otherwise echo paths or document-derived parse errors to stderr.
        with open(os.devnull, "w") as sink:
            for fd in (1, 2):
                try:
                    os.dup2(sink.fileno(), fd)
                except OSError:
                    pass
        from . import formats

        if name not in OPERATIONS:
            raise ValueError()
        if name in ("word_pdf", "text_pdf"):
            os.environ["QT_QPA_PLATFORM"] = "offscreen"
            from PySide6.QtWidgets import QApplication

            app = QApplication.instance() or QApplication([])
        result = getattr(formats, name)(*args)
        if isinstance(result, bytes):
            buf = b"B" + result
        else:
            buf = b"J" + json.dumps(result, ensure_ascii=False).encode()
        if len(buf) > MAX_RESULT:
            raise ValueError()
        channel.send_bytes(buf)
    except BaseException:
        try:
            channel.send_bytes(b"E")
        except OSError:
            pass
    finally:
        channel.close()


def run(name, *args):
    if name not in OPERATIONS:
        raise ValueError("Unsupported document operation.")
    ctx = multiprocessing.get_context("spawn")
    recv, send = ctx.Pipe(duplex=False)
    child = ctx.Process(target=_worker, args=(send, name, args), daemon=True)
    try:
        child.start()
        send.close()
        if not recv.poll(50):
            raise TimeoutError("Document operation timed out.")
        try:
            data = recv.recv_bytes(MAX_RESULT)
        except (EOFError, OSError):
            raise ValueError(
                "Document worker could not complete the operation."
            ) from None
        if data[:1] == b"B":
            return data[1:]
        if data[:1] == b"J":
            return json.loads(data[1:])
        raise ValueError("Document could not be processed within the supported limits.")
    finally:
        recv.close()
        send.close()
        if child.pid:
            child.join(0.25)
            if child.is_alive():
                child.kill()
                child.join(2)
            child.close()


def text(name, data):
    return run("text", name, data)


def paragraphs(data):
    return run("paragraphs", data)


def word(body):
    return run("word", body)


def edit_word(data, action, index=0, replacement=""):
    return run("edit_word", data, action, index, replacement)


def pdf(parts, compress=False):
    if sum(len(data) for data, _, _ in parts) > MAX_INPUT:
        raise ValueError("Combined input exceeds 30 MiB.")
    return run("pdf", parts, compress)


def ocr(data, name, page=1):
    return run("ocr", data, name, page)


def text_pdf(body):
    return run("text_pdf", body)


def word_pdf(data):
    return run("word_pdf", data)


def pdf_to_text(data):
    return run("pdf_to_text", data)
