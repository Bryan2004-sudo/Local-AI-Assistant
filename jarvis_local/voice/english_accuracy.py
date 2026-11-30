"""Offline dictation. Capture and recognition run separately so releasing the button closes the device promptly."""
import json
import queue
import threading
import time
from pathlib import Path

DEFAULT_INPUT = "Windows default input"
ENHANCED = "vosk-model-en-us-0.22-lgraph"
AUTO_MODEL = "Enhanced English if installed"
SMALL_MODEL = "Small English"

def input_devices(sd):
    apis = sd.query_hostapis()
    return {f"{d['name']} ({apis[d['hostapi']]['name']})": i
            for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0}

def input_names():
    try:
        import sounddevice as sd
        return [DEFAULT_INPUT, *input_devices(sd)]
    except Exception:
        return [DEFAULT_INPUT]

def model_path(small, preference):
    enhanced = Path(small).parent / ENHANCED
    if preference != SMALL_MODEL and (enhanced / "am/final.mdl").is_file():
        return enhanced
    return Path(small)

def mic_format(sd, name):
    device = None if name == DEFAULT_INPUT else input_devices(sd).get(name)
    if device is None and name != DEFAULT_INPUT:
        raise ValueError("Selected microphone is disconnected.")
    info = sd.query_devices(device, "input")
    native = round(info["default_samplerate"])
    for rate in dict.fromkeys([16000, native, 48000, 44100]):
        if not 16000 <= rate <= 96000:
            continue
        try:
            sd.check_input_settings(device=device, channels=1, dtype="int16", samplerate=rate)
            return device, rate, info["name"]
        except sd.PortAudioError:
            continue
    raise ValueError("Unsupported input format.")

class Listener:
    def __init__(self, events):
        self.events = events
        self.stop_flag = threading.Event()
        self.cancel_flag = threading.Event()
        self.thread = None
        self.model = None
        self.model_folder = None
        self.device = DEFAULT_INPUT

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
        self.thread = threading.Thread(target=self._listen, args=(folder,wake,hold,interrupt), daemon=True)
        self.thread.start()
        return True

    def _listen(self, folder, wake, hold, interrupt):
        heard = ""
        error = ""
        preview = hold
        capture = None
        try:
            import sounddevice as sd
            from vosk import Model, KaldiRecognizer, SetLogLevel
            root = Path(folder)
            if not (root / "am/final.mdl").is_file() or not (root / "conf/model.conf").is_file():
                raise ValueError("Missing model")
            device, rate, name = mic_format(sd, self.device)
            blocks = queue.Queue(maxsize=1600)
            closed = threading.Event()
            dropped = threading.Event()
            failed = threading.Event()

            next_meter = 0.0
            def callback(data, frames, timing, status):
                nonlocal next_meter
                if self.stop_flag.is_set():
                    return
                if status.input_overflow:
                    dropped.set()
                now = time.monotonic()
                if now >= next_meter:
                    next_meter = now + .4
                    peak = max((abs(v) for v in memoryview(data).cast("h")[::8]), default=0)
                    level = "very low" if peak < 160 else "near maximum" if peak >= 32000 else "signal detected"
                    try:
                        self.events.put_nowait(("mic_level", level))
                    except queue.Full:
                        pass
                try:
                    blocks.put_nowait(bytes(data))
                except queue.Full:
                    dropped.set()

            def record():
                try:
                    if self.stop_flag.is_set():
                        return
                    with sd.RawInputStream(device=device, channels=1, dtype="int16", samplerate=rate,
                                           blocksize=rate//40, callback=callback):
                        self.events.put(("mic_ready", name))
                        self.stop_flag.wait(145 if wake else 35)
                except Exception:
                    failed.set()
                finally:
                    closed.set()
                    self.events.put(("mic_closed", None))

            capture = threading.Thread(target=record, daemon=True)
            capture.start()
            SetLogLevel(-1)
            if self.model_folder != str(root):
                self.model = None
                self.model_folder = None
                self.model = Model(str(root))
                self.model_folder = str(root)
            def recognizer(keyword):
                if keyword:
                    return KaldiRecognizer(self.model, rate, json.dumps(["hey nova","[unk]"]))
                rec = KaldiRecognizer(self.model, rate)
                rec.SetWords(True)
                return rec

            rec = recognizer(wake)
            words = []
            confidence = []
            def collect(result):
                phrase = result.get("text","").strip()
                if phrase:
                    words.append(phrase)
                    confidence.extend(w["conf"] for w in result.get("result",[]) if "conf" in w)
                return bool(phrase)

            deadline = time.monotonic() + (120 if wake else 35)
            quiet = loud = total = 0
            pause = None
            while not self.cancel_flag.is_set():
                if time.monotonic() >= deadline:
                    self.stop_flag.set()
                if closed.is_set() and blocks.empty():
                    break
                try:
                    data = blocks.get(timeout=.08)
                except queue.Empty:
                    continue
                samples = memoryview(data).cast("h")[::8]
                peak = max((abs(v) for v in samples), default=0)
                if not wake:
                    total += 1
                    quiet += peak < 160
                    loud += sum(abs(v)>=32750 for v in samples)>len(samples)*.03
                finished = rec.AcceptWaveform(data)
                if interrupt and (finished or json.loads(rec.PartialResult()).get("partial")):
                    self.events.put(("speaking", None))
                    interrupt = False
                if finished:
                    result = json.loads(rec.Result())
                    if wake and result.get("text","").strip() == "hey nova":
                        wake = False
                        rec = recognizer(False)
                        deadline = time.monotonic()+20
                        self.events.put(("awake",None))
                    elif not wake and collect(result) and not hold:
                        pause = 0
                elif pause is not None:
                    # Allow a short thinking pause at an endpoint. Resumed speech
                    # continues until its own endpoint or the session limit.
                    if peak > 650 or json.loads(rec.PartialResult()).get("partial"):
                        pause = None
                    else:
                        pause += len(data)/(2*rate)
                        if pause >= .7:
                            self.stop_flag.set()
            if not wake and not self.cancel_flag.is_set():
                collect(json.loads(rec.FinalResult()))
                heard = " ".join(words)[:4000]
            if failed.is_set():
                error = "Microphone unavailable. Check Input microphone in Settings and Windows microphone access."
            elif dropped.is_set():
                error = "Some audio was dropped. Review the transcript or try again with other heavy apps closed."
            elif not wake and total and loud/total > .1:
                error = "Input is clipping. Lower the microphone input volume and review the transcript."
            elif not wake and (not heard or quiet >= total*.96):
                error = ("Very little sound reached Nova. Check the selected input or move the mic closer."
                         if quiet >= total*.96 else "No clear words detected. Try Hold to talk and wait for the listening indicator.")
            elif heard and (not confidence or min(confidence)<.60 or sum(confidence)/len(confidence)<.80):
                error = "Some words were uncertain. Review the transcript before sending."
            preview = hold or bool(error)
        except Exception:
            error = "Voice unavailable. Check the selected microphone, Windows microphone access, and the installed local speech model."
        finally:
            self.stop_flag.set()
            if capture is not None:
                capture.join()
            if self.cancel_flag.is_set():
                heard, error = "", ""
            tag = "voice_preview" if preview and heard else "voice"
            self.events.put((tag, (heard, error)))
