"""Local radio recordings. Only the fixed event and take names are used."""
from dataclasses import dataclass
from pathlib import Path
import random
import stat
import struct
import wave
from radio_signals import EXTRA

EVENTS = ('test', 'join', 'formed', 'left', 'right', 'trail', 'lost', 'rejoin', 'pause', 'resume') + EXTRA
TAKES = ('A', 'B', 'C')
# wave can also raise RuntimeError when a chunk extends beyond the RIFF file.
BAD_CLIP = (OSError, ValueError, EOFError, RuntimeError, struct.error, wave.Error)


@dataclass(frozen=True)
class Clip:
    rate: int
    channels: int
    pcm: bytes

    @property
    def seconds(self):
        return len(self.pcm) / (2 * self.channels * self.rate)


def read_clip(path: Path):
    """Reject corrupt or oversized files before sending anything to Windows."""
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or not 44 < info.st_size <= 2_100_000:
        raise ValueError('Expected a short, regular WAV file.')
    with wave.open(str(path), 'rb') as inp:
        n, rate, channels = inp.getnframes(), inp.getframerate(), inp.getnchannels()
        if (inp.getsampwidth() != 2 or channels not in (1, 2)
                or not 8000 <= rate <= 48000 or not 0 < n <= rate * 10):
            raise ValueError('Use 16-bit PCM, 8-48 kHz, mono or stereo, up to 10 seconds.')
        audio = inp.readframes(n)
        if len(audio) != n * 2 * channels:
            raise ValueError('Incomplete WAV.')
    return Clip(rate, channels, audio)


class Pack:
    """Cache only the current version of each clip, including failed reads."""
    def __init__(self, root):
        self.root = root
        self.cache = {}

    def clips(self, event):
        available = {}
        for take in TAKES:
            path = self.root / take / (event + '.wav')
            try:
                info = path.stat()
            except OSError:
                self.cache.pop(path, None)
                continue
            version = info.st_ino, info.st_mtime_ns, info.st_size
            if path not in self.cache or self.cache[path][0] != version:
                try:
                    clip = read_clip(path)
                except BAD_CLIP:
                    clip = None
                self.cache[path] = version, clip
            clip = self.cache[path][1]
            if clip is not None:
                available[take] = clip
        return available


class Rotation:
    """Random draws without replacement, with a separate history per event."""
    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.last = {}
        self.remaining = {}

    def choose(self, event, takes, preferred=None):
        # Drop missing files mid-round. A new file joins on the next refill.
        left = [take for take in self.remaining.get(event, ()) if take in takes]
        if not left:
            left = list(takes)
        if not left:
            return None
        options = [t for t in left if t != self.last.get(event)] or left
        chosen = preferred if preferred in options else self.rng.choice(options)
        left.remove(chosen)
        self.remaining[event] = left
        self.last[event] = chosen
        return chosen
