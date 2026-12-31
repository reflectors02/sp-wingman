"""Observe desktop panel snapshots. All sound plays outside the flight loop."""
from array import array
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import wave

from paths import HOME
from radio_clips import EVENTS, Pack, Rotation
from radio_events import Detector


def validate(settings):
    if (type(settings) is not dict or settings.keys() != {'enabled', 'volume'}
            or type(settings['enabled']) is not bool or type(settings['volume']) is not int
            or not 0 <= settings['volume'] <= 100):
        raise ValueError('Invalid radio settings.')
    return settings.copy()


def write_wav(path, clip, volume):
    pcm = clip.pcm
    if volume != 100:
        gain = volume / 100
        samples = array('h', pcm)
        pcm = array('h', (int(x * gain) for x in samples)).tobytes()
    with wave.open(str(path), 'wb') as out:
        out.setparams((clip.channels, 2, clip.rate, 0, 'NONE', 'not compressed'))
        out.writeframes(pcm)


class Player:
    """WinSound needs a file for async playback. Alternate files on preview."""
    def __init__(self):
        self.temp = None
        self.number = 0
        try:
            import winsound
            self.backend = winsound
        except ImportError:
            self.backend = None
        self.ready = self.backend is not None

    def play(self, clip, volume):
        if self.temp is None:
            self.temp = tempfile.TemporaryDirectory(prefix='Wingman-radio-', ignore_cleanup_errors=True)
        self.number ^= 1
        path = Path(self.temp.name) / f'clip{self.number}.wav'
        write_wav(path, clip, volume)
        w = self.backend
        w.PlaySound(str(path), w.SND_FILENAME | w.SND_ASYNC | w.SND_NODEFAULT)

    def stop(self):
        if self.temp:
            self.backend.PlaySound(None, 0)

    def close(self):
        try:
            self.stop()
        finally:
            if self.temp:
                self.temp.cleanup()


class Radio:
    def __init__(self, panel, home=HOME, player=None, start=True):
        self.panel = panel
        self.player = player or Player()
        self.pack = Pack(home / 'voices' / 'Takes')
        self.live = Rotation()
        self.preview = Rotation()
        self.pause_take = None
        self.detector = Detector()
        self.config = home / 'radio.json'
        self.options = dict(enabled=False, volume=65)
        self.message = ''
        self.until = 0.
        self.pending = None
        self.reset = False
        self.lock = threading.RLock()
        self.closing = threading.Event()
        self.worker = None
        try:
            self.options = validate(json.loads(self.config.read_text(encoding='utf-8')))
        except FileNotFoundError:
            pass
        except (ValueError, OSError, RecursionError):
            self.message = 'Could not read the radio settings. Save again to reset them.'
        if start:
            self.worker = threading.Thread(target=self._run, name='Wingman radio', daemon=True)
            self.worker.start()

    def status(self):
        with self.lock:
            counts = {event: len(self.pack.clips(event)) for event in EVENTS}
            note = 'Listening for flight changes.' if self.options['enabled'] else 'In-flight radio off.'
            if not self.options['volume']:
                note = 'Volume is zero.'
            return dict(self.options, ready=self.player.ready, counts=counts,
                        message=self.message or note)

    def _save(self, settings):
        tmp = None
        try:
            with tempfile.NamedTemporaryFile('w', dir=self.config.parent, delete=False,
                                             prefix='.radio-', suffix='.tmp', encoding='utf-8') as out:
                tmp = Path(out.name)
                json.dump(settings, out)
            os.replace(tmp, self.config)
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)
        if (self.options['enabled'] != settings['enabled'] or
                bool(self.options['volume']) != bool(settings['volume'])):
            self.detector = Detector()
            self.pause_take = None
        self.options = settings
        self.pending = None
        self.reset = True
        self.message = ''

    def control(self, obj):
        if type(obj) is not dict:
            raise ValueError('Expected an object.')
        fields = obj.copy()
        action = fields.pop('action', None)
        with self.lock:
            if self.closing.is_set():
                raise ValueError('Radio closed.')
            if action == 'save':
                self._save(validate(fields))
            elif action == 'test' and fields.keys() == {'volume', 'event'} and fields['event'] in EVENTS:
                volume = validate(dict(enabled=False, volume=fields['volume']))['volume']
                self.pending = (fields['event'], volume) if volume else None
                self.message = 'Preview requested.' if volume else 'Volume is zero.'
            else:
                raise ValueError('Invalid radio action.')
            return self.status()

    def _play(self, event, volume, preview, now):
        available = self.pack.clips(event)
        rotation = self.preview if preview else self.live
        # Matching dialogue on pause/resume is useful when the same take
        # is still available. Never break the no-repeat rule to force a pair.
        preferred = None
        if not preview and event in ('pause', 'resume', 'lost'):
            if event == 'resume':
                preferred = self.pause_take
            self.pause_take = None
        take = rotation.choose(event, available, preferred)
        if take is None:
            self.message = f'No playable {event} recordings.'
            return
        clip = available[take]
        self.player.play(clip, volume)
        if not preview and event == 'pause':
            self.pause_take = take
        self.until = now + clip.seconds + .25
        label = 'Preview' if preview else 'Last call'
        self.message = f'{label} · {event.capitalize()} · Take {take}'

    def _tick(self, now):
        if self.reset:
            self.reset = False
            self.until = 0.
            self.player.stop()
        if not self.player.ready:
            self.pending = None
            return
        if self.pending:
            event, volume = self.pending
            self.pending = None
            self._play(event, volume, True, now)
            return
        if not self.options['enabled'] or not self.options['volume']:
            return
        state = self.panel.snapshot
        if state.get('stopped') or state.get('standby') or not state.get('live'):
            self.pause_take = None
        elif now < self.until:
            # Wait for the current call, then read fresh state. No queue of
            # old position commands to play after they have gone stale.
            return
        event = self.detector.update(state, now)
        if event:
            self._play(event, self.options['volume'], False, now)

    def _run(self):
        try:
            while not self.closing.wait(.15):
                with self.lock:
                    try:
                        self._tick(time.monotonic())
                    except (RuntimeError, OSError, ValueError, wave.Error):
                        self.message = 'Cannot play this call. Check the WAVs and Windows audio output.'
        finally:
            self.player.close()

    def close(self):
        self.closing.set()
        if self.worker:
            self.worker.join(timeout=1.)
        else:
            self.player.close()
