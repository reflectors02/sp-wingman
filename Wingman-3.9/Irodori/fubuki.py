"""Generate 72 new Japanese radio clips with local speech.cpp / Irodori v5.

Python 3.10+, standard library only. No game process, keys, network listener,
or Amadeus settings. See README.txt for setup and usage.
"""
from __future__ import annotations

import argparse
from array import array
import base64
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import wave
import webbrowser

BASE = Path(__file__).resolve().parent
EVENTS = dict(
    damage="Aircraft damage", destroyed="Aircraft lost", guns="Gunfire",
    missile="Missile launch", rocket="Rocket launch", bomb="Bomb release",
    lock="Target locked", locked="Lock warning", incoming="Missile inbound",
    empty="Weapon empty", takeoff="Takeoff", landed="Touchdown",
    gear_up="Gear up", fuel_low="Low fuel", high_g="High G",
    terrain="Ground proximity", bank="Hard turn", dive="Steep descent",
    traffic="Closing traffic", leader_damage="Leader damaged",
    leader_destroyed="Leader lost", leader_fire="Leader firing",
    leader_locked="Lock on leader", leader_incoming="Missile at leader")
MODELS = ("irodori-tts-v5-pdd4", "irodori-tts-v5", "irodori-tts-v5-pdd2", "irodori-tts-v5-mf")
ENV = dict(os.environ, SPEECH_NO_UPDATE_CHECK="1")
CAPTION = "若い女性の澄んだ明るい声。やや高めで、素直で親しみやすく、芯のある声質。"
ANCHOR = "司令官、吹雪です。今日はずいぶん遠くまで見えますね。ほら、雲の切れ間から海が見えます。あの辺りが、私たちの帰る港です！"
DIRECTION = "はきはきした丁寧な口調で、嬉しそうに自然に話す。"
# Use kana for difficult readings. Keep the written Japanese on the audition sheet.
READINGS = {"吹雪": "ふぶき", "一機": "いっき", "脚": "あし", "後方": "こうほう",
            "司令官機": "しれいかんき", "兵装": "へいそう", "残弾": "ざんだん", "捉え": "とらえ"}


def read_lines():
    lines = json.loads((BASE / "lines.json").read_text(encoding="utf-8-sig"))
    if not isinstance(lines, dict) or lines.keys() != EVENTS.keys():
        raise ValueError("Keep all 24 event names in lines.json.")
    for name, takes in lines.items():
        if not isinstance(takes, list) or len(takes) != 3:
            raise ValueError(f"{name} needs takes A, B and C.")
        for row in takes:
            if not isinstance(row, list) or len(row) != 3 or not all(
                    isinstance(t, str) and t.strip() for t in row):
                raise ValueError(f"{name} needs Japanese, English and delivery for each take.")
    return lines


def pronunciation(text):
    for word, reading in READINGS.items():
        text = text.replace(word, reading)
    return text.replace("　", " ")


def find_exe(given):
    binary = "speech.exe" if os.name == "nt" else "speech"
    home = Path.home()
    amadeus = home / "Amadeus"
    local = Path(os.environ.get("LOCALAPPDATA", home / "AppData/Local"))
    custom = given or os.environ.get("IRODORI_SPEECH")
    if custom:
        p = Path(os.path.expandvars(str(custom))).expanduser()
        if p.is_dir():
            p = p / binary
        if p.is_file():
            return p.resolve()
        raise FileNotFoundError(f"No speech.cpp executable at {p}")
    for directory in (amadeus / "runtime/tools/irodori", amadeus / "speech",
                      local / "Programs/speech.cpp/current", BASE / "speech", BASE):
        p = directory / binary
        if p.is_file():
            return p.resolve()
    found = shutil.which(binary)
    if found:
        return Path(found).resolve()
    raise FileNotFoundError(
        r'Cannot find speech.exe. Use python fubuki.py --speech "D:\path\to\speech.exe" '
        "or set IRODORI_SPEECH to its full path.")


def get_model(exe, requested, ref):
    if requested and Path(requested).expanduser().is_file():
        return str(Path(requested).expanduser().resolve())
    if requested and requested not in MODELS:
        raise ValueError("Use a supported v5 model name or an existing local Irodori GGUF file.")
    query = subprocess.run([str(exe), "models", "--json"], cwd=exe.parent,
                           env=ENV, capture_output=True, timeout=30)
    if query.returncode:
        raise RuntimeError("speech models --json failed. Check speech.cpp v0.20.1 or newer.\n"
                           + query.stderr.decode("utf-8", "replace")[-600:])
    catalog = json.loads(query.stdout)
    cached = {}
    for m in catalog["models"]:
        if m["name"] not in MODELS:
            continue
        files = [f for f in m["files"] if f.get("fetched") is True]
        if not files:
            continue
        default = next((f for f in files if f.get("type") == m.get("type")), None)
        cached[m["name"]] = m["name"] if default else m["name"] + ":" + files[0]["type"]
    for name in ([requested] if requested else MODELS):
        if name in cached:
            if not ref and name.endswith("-mf"):
                raise ValueError("The cached MF model needs a reference. Drag a clean WAV onto "
                                 "GENERATE.cmd, or provide --reference.")
            return cached[name]
    raise RuntimeError(f"No cached {requested or 'Irodori v5'} model found. Check SPEECH_MODEL_DIR "
                       "or pass --model with the local .gguf path. To install PDD4 intentionally, "
                       f'run "{exe}" pull irodori-tts-v5-pdd4 (about 1.76 GB).')


class TakeError(ValueError):
    """A recoverable problem with one generated take."""


class Worker:
    """One local speech.cpp child process. No port or server required."""
    def __init__(self, proc):
        self.proc = proc
        self.inbox = queue.Queue()

        def read_stdout():
            try:
                for raw in proc.stdout:
                    self.inbox.put(raw)
            finally:
                self.inbox.put(None)

        threading.Thread(target=read_stdout, daemon=True).start()
        ready = self.receive()
        if ready["type"] != "ready":
            raise RuntimeError("No speech.cpp worker ready message.")
        model = ready["model"]
        self.rate = model["sample_rate"]
        if not 8000 <= self.rate <= 48000 or "irodori" not in model["name"].lower():
            raise RuntimeError("Expected an Irodori model with an 8-48 kHz sample rate.")
        self.options = {opt["name"] for opt in model.get("options", [])}
        print(f'Loaded {model["name"]} on {model.get("device", "default")}, {self.rate} Hz.')

    def receive(self):
        try:
            raw = self.inbox.get(timeout=240)
        except queue.Empty as e:
            raise TimeoutError("Irodori did not respond for 4 minutes. Try --device cpu.") from e
        if not raw:
            raise RuntimeError("speech.cpp exited. See its error above. Try --device cpu if GPU memory is low.")
        msg = json.loads(raw)
        if msg.get("type") in ("fatal", "error", "cancelled"):
            detail = msg.get("error", {}).get("message") or msg["type"]
            if msg["type"] == "error" and msg.get("id") and msg["id"] != "register":
                raise TakeError(detail)
            raise RuntimeError("speech.cpp: " + detail)
        return msg

    def request(self, kind, ident, **fields):
        cmd = dict(type=kind, id=ident, **fields)
        self.proc.stdin.write((json.dumps(cmd, ensure_ascii=False) + "\n").encode("utf-8"))
        self.proc.stdin.flush()
        pcm = bytearray()
        seq = 0
        while True:
            msg = self.receive()
            if msg.get("id") != ident:
                raise RuntimeError("Unexpected worker response ID.")
            if msg["type"] == "progress":
                continue
            if msg["type"] == "chunk":
                if msg["seq"] != seq:
                    raise RuntimeError("Out-of-order audio chunk.")
                pcm.extend(base64.b64decode(msg["pcm"], validate=True))
                seq += 1
                continue
            if msg["type"] != "end":
                raise RuntimeError("Unexpected worker message: " + str(msg["type"]))
            if kind == "synthesize":
                if msg.get("stop") != "complete":
                    raise TakeError(f'Incomplete speech ({msg.get("stop")})')
                if not pcm or len(pcm) != 2 * msg["samples"]:
                    raise TakeError("Empty or incomplete audio.")
            return pcm


@contextmanager
def start_worker(exe, model, device):
    proc = subprocess.Popen([str(exe), "worker", model, "--device", device],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=exe.parent, env=ENV)
    try:
        yield Worker(proc)
    finally:
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdout.close()


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        stream.write(data)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def make_wav(pcm, rate, anchor):
    """Cut only quiet outer margins, leave 85/145 ms, cap gain at 6 dB."""
    a = array("h")
    a.frombytes(pcm)
    if sys.byteorder != "little":
        a.byteswap()
    peak = max(map(abs, a), default=0)
    if peak < 600:
        raise TakeError("Too quiet to use.")
    threshold = max(40, peak // 180)
    left = next(i for i, v in enumerate(a) if abs(v) >= threshold)
    right = len(a) - next(i for i, v in enumerate(reversed(a)) if abs(v) >= threshold)
    if (right - left) / rate < (2 if anchor else .22):
        raise TakeError("Too little audible speech.")
    a = a[max(0, left - rate * 85 // 1000): right + rate * 145 // 1000]
    if len(a) > rate * (30 if anchor else 10):
        raise TakeError("Clip too long. Shorten the line in lines.json.")
    gain = min(2., 26000 / peak)
    a = array("h", (round(x * gain) for x in a))
    if sys.byteorder != "little":
        a.byteswap()
    raw = io.BytesIO()
    with wave.open(raw, "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        w.writeframes(a.tobytes())
    return raw.getvalue()


def duration(data, anchor=False):
    with wave.open(io.BytesIO(data), "rb") as w:
        n = w.getnframes()
        rate = w.getframerate()
        if (w.getsampwidth() != 2 or w.getnchannels() != 1 or not 8000 <= rate <= 48000
                or not .25 < n / rate <= (30 if anchor else 10)
                or len(w.readframes(n)) != n * 2):
            raise TakeError("Invalid cached WAV.")
        return n / rate


def key(*data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:20]


def render(worker, path, ident, options, anchor=False):
    if path.is_file():
        data = path.read_bytes()
        try:
            duration(data, anchor)
            return data
        except (wave.Error, ValueError, EOFError):
            print("Rebuilding incomplete clip", ident)
    for attempt in range(2):
        try:
            req = dict(options, seed=options["seed"] + attempt * 7919)
            pcm = worker.request("synthesize", f"{ident}-{attempt}", **req)
            data = make_wav(pcm, worker.rate, anchor)
            duration(data, anchor)
            atomic_write(path, data)
            return data
        except TakeError as error:
            if attempt:
                raise TakeError(f"{ident}: {error} Re-run to resume, or try another seed.") from error
            print(f"{ident}: {error} Retrying with another seed.", flush=True)


def generate(worker, model, lines, reference, out, args):
    cache = out / "cache"
    if reference is None:
        if worker.options and "voice_caption" not in worker.options:
            raise ValueError("This model needs a reference WAV. Drop it on GENERATE.cmd.")
        options = dict(voice="none", voice_caption=CAPTION, instructions=DIRECTION,
                       text=pronunciation(ANCHOR), seed=args.voice_seed)
        reference = cache / ("original-" + key(model, options) + ".wav")
        print("Using an original synthetic speaker. No reference was supplied.", flush=True)
        render(worker, reference, "original", options, True)
    print("Speaker WAV:", reference)
    worker.request("add_voice", "register", name="fubuki", path=str(reference))
    identity = hashlib.sha256(reference.read_bytes()).hexdigest()
    clips = {event: {} for event in EVENTS if event in args.events}
    total = len(clips) * len(args.takes)
    count = 0
    for j, take in enumerate("ABC"):
        if take not in args.takes:
            continue
        for i, event in enumerate(EVENTS):
            if event not in clips:
                continue
            jp, en, delivery = lines[event][j]
            options = dict(voice="fubuki", text=pronunciation(jp),
                           instructions=delivery, seed=args.seed + j * 100 + i)
            name = take + "-" + event
            cache_path = cache / f"{name}-{key('v1', model, identity, options)}.wav"
            count += 1
            print(f"[{count:02d}/{total}] {name:19}  {jp}", flush=True)
            data = render(worker, cache_path, name, options)
            atomic_write(out / "Takes" / take / (event + ".wav"), data)
            clips[event][take] = data
    return clips


def export(out, lines, clips):
    entries = []
    for event, files in clips.items():
        takes = []
        for take, data in files.items():
            jp, en, _ = lines[event]["ABC".index(take)]
            takes.append(dict(tag=take, jp=jp, en=en, seconds=round(duration(data), 2),
                              wav=base64.b64encode(data).decode("ascii")))
        entries.append(dict(id=event, title=EVENTS[event], takes=takes))
    template = (BASE / "audition.template").read_text(encoding="utf-8")
    payload = json.dumps(entries, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    page = template.replace("/*__ENTRIES__*/", payload)
    atomic_write(out / "Audition.html", page.encode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, help="Clean single-speaker WAV. Default is fubuki.wav if present.")
    parser.add_argument("--speech", help="Full path to speech.exe")
    parser.add_argument("--model", help="Cached Irodori v5 alias or full local GGUF path")
    parser.add_argument("--device", default="auto", choices=("auto", "gpu", "cpu"))
    parser.add_argument("--output", type=Path, default=BASE / "Output")
    parser.add_argument("--seed", type=int, default=1712, help="Base performance seed")
    parser.add_argument("--voice-seed", type=int, default=114, help="Original speaker seed")
    parser.add_argument("--list", action="store_true", help="Print the bilingual script and exit")
    parser.add_argument("--open", action="store_true", help="Open the finished audition sheet")
    parser.add_argument("--events", nargs="+", choices=tuple(EVENTS), default=tuple(EVENTS),
                        help="Render a subset of events, e.g. --events damage bank dive")
    parser.add_argument("--takes", nargs="+", choices=tuple("ABC"), default=tuple("ABC"),
                        help="Render a subset of takes, e.g. --takes A C")
    args = parser.parse_args()
    args.takes = set(args.takes)
    lines = read_lines()
    if args.list:
        for event, label in EVENTS.items():
            if event not in args.events:
                continue
            print(f"\n{label} ({event}.wav)")
            for tag, (jp, en, _) in zip("ABC", lines[event]):
                if tag not in args.takes:
                    continue
                print(f" {tag}  {jp}  /  {en}")
        return
    if not all(0 <= n < 2**31 for n in (args.voice_seed, args.seed)):
        parser.error("Use a seed between 0 and 2147483647.")
    ref = args.reference
    if ref is None and (BASE / "fubuki.wav").is_file():
        ref = BASE / "fubuki.wav"
    if ref is not None:
        ref = ref.expanduser().resolve()
        if not ref.is_file() or ref.suffix.lower() != ".wav":
            parser.error(f"Expected a WAV file at {ref}")
        with ref.open("rb") as f:
            header = f.read(12)
        if header[:4] not in (b"RIFF", b"RF64") or header[8:12] != b"WAVE":
            parser.error("The reference is not a WAV recording. Export it as PCM WAV first.")
    out = args.output.expanduser().resolve()
    exe = find_exe(args.speech)
    print("Speech engine:", exe, flush=True)
    model = get_model(exe, args.model, ref)
    print("Loading", model, "…", flush=True)
    with start_worker(exe, model, args.device) as worker:
        clips = generate(worker, model, lines, ref, out, args)
    export(out, lines, clips)
    page = out / "Audition.html"
    print(f"\nReady! Listen in {page}")
    print("Drag this folder onto Wingman’s IMPORT_VOICES.cmd to install your recordings.")
    print(out / "Takes")
    if args.open:
        webbrowser.open(page.as_uri())


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nCancelled. Run again to reuse completed takes.")
    except (OSError, ValueError, RuntimeError, KeyError, EOFError, wave.Error,
            subprocess.SubprocessError) as e:
        sys.exit(f"\nGeneration stopped. {e}")
