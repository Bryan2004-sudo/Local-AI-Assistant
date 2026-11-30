"""Vosk keyword/dictation controller. The callback holds audio in bounded RAM only."""

import json
import queue
import threading
import time
from pathlib import Path


class Listener:
    def __init__(self, events):
        self.events = events
        self.stop_flag = threading.Event()
        self.cancel_flag = threading.Event()
        self.thread = None
        self.model = None
        self.model_folder = None

    def active(self):
        return bool(self.thread and self.thread.is_alive())

    def stop(self, discard=False):
        if discard:
            self.cancel_flag.set()
        self.stop_flag.set()

    def start(self, folder, wake=False, hold=False, interrupt=False):
        if self.active():
            return False
        self.stop_flag.clear()
        self.cancel_flag.clear()
        self.thread = threading.Thread(
            target=self._listen, args=(folder, wake, hold, interrupt), daemon=True
        )
        self.thread.start()
        return True

    def _listen(self, folder, wake, hold, interrupt):
        heard = ""
        error = ""
        parts = []
        try:
            import sounddevice as sd
            from vosk import Model, KaldiRecognizer, SetLogLevel

            root = Path(folder)
            if (
                not (root / "am/final.mdl").is_file()
                or not (root / "conf/model.conf").is_file()
            ):
                raise ValueError("Speech model unavailable.")
            SetLogLevel(-1)
            if self.model is None or self.model_folder != str(root):
                self.model = Model(str(root))
                self.model_folder = str(root)
            if self.stop_flag.is_set():
                return
            rec = (
                KaldiRecognizer(self.model, 16000, json.dumps(["hey nova", "[unk]"]))
                if wake
                else KaldiRecognizer(self.model, 16000)
            )
            blocks = queue.Queue(12)

            def callback(indata, frames, timing, status):
                if self.stop_flag.is_set():
                    return
                try:
                    blocks.put_nowait(bytes(indata))
                except queue.Full:
                    pass

            deadline = time.monotonic() + (120 if wake else 35)
            with sd.RawInputStream(
                samplerate=16000,
                blocksize=1600,
                dtype="int16",
                channels=1,
                callback=callback,
            ):
                while not self.stop_flag.is_set() and time.monotonic() < deadline:
                    try:
                        audio = blocks.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    finished = rec.AcceptWaveform(audio)
                    if interrupt and (
                        finished or json.loads(rec.PartialResult()).get("partial")
                    ):
                        self.events.put(("speaking", None))
                        interrupt = False
                    if finished:
                        phrase = json.loads(rec.Result()).get("text", "").strip()
                        if wake:
                            if phrase == "hey nova":
                                wake = False
                                deadline = time.monotonic() + 20
                                rec = KaldiRecognizer(self.model, 16000)
                                self.events.put(("awake", None))
                        elif phrase:
                            parts.append(phrase)
                            if not hold:
                                break
            if not wake and not self.cancel_flag.is_set():
                tail = json.loads(rec.FinalResult()).get("text", "").strip()
                if tail:
                    parts.append(tail)
                heard = " ".join(parts)[:4000]
        except Exception:
            error = "Voice unavailable. Check the local speech model, microphone permission and 16 kHz input device."
        finally:
            self.events.put(
                ("voice", ("" if self.cancel_flag.is_set() else heard, error))
            )
