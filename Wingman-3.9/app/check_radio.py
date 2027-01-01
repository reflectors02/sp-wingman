"""Offline playback checks using short generated fixtures and a silent speaker."""
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from import_voices import install
from radio import Radio, write_wav
from radio_clips import Clip, EVENTS, TAKES, Rotation, read_clip


class Speaker:
    ready = True

    def __init__(self):
        self.calls = []
        self.closed = False

    def play(self, clip, volume):
        self.calls.append((clip, volume))

    def stop(self):
        pass

    def close(self):
        self.closed = True


def check_rotation():
    rng = random.Random(380)
    for n in range(1, 4):
        rotation = Rotation(rng)
        group = TAKES[:n]
        draws = {event: [] for event in EVENTS}
        for _ in range(30):
            for event in EVENTS:
                draws[event].append(rotation.choose(event, group))
        for series in draws.values():
            for start in range(0, len(series), n):
                assert set(series[start:start+n]) == set(group)
            if n > 1:
                assert all(a != b for a, b in zip(series, series[1:]))
        if n == 3:
            assert len({tuple(series[:3]) for series in draws.values()}) > 1
    assert rotation.choose('join', ()) is None


def run():
    check_rotation()
    with TemporaryDirectory() as td:
        root = Path(td)
        source = root / 'Output' / 'Takes'
        for j, take in enumerate(TAKES):
            (source / take).mkdir(parents=True)
            for i, event in enumerate(EVENTS):
                sample = (1000 * (j+1) + i).to_bytes(2, 'little')
                write_wav(source / take / (event+'.wav'), Clip(8000, 1, sample*2400), 100)
        (source / 'A' / 'private.wav').write_bytes(b'not part of this pack')
        first = install(root, root)
        assert first is None
        dest = root / 'voices' / 'Takes'
        assert len(list(dest.glob('*/*'))) == len(EVENTS)*3
        assert not (dest / 'A' / 'private.wav').exists()
        backup = install(source, root)
        assert backup and (backup / 'C' / 'test.wav').is_file()
        (source / 'C' / 'resume.wav').write_bytes(b'bad')
        try:
            install(root / 'Output', root)
        except ValueError:
            pass
        else:
            raise AssertionError('Corrupt import replaced a working pack')
        assert read_clip(dest / 'C' / 'resume.wav').rate == 8000

        panel = SimpleNamespace(snapshot=dict(phase='Waiting', live=False, mode='trail'))
        speaker = Speaker()
        r = Radio(panel, root, speaker, start=False)
        assert not r.status()['enabled'] and set(r.status()['counts'].values()) == {3}
        for event in EVENTS:
            for i in range(6):
                r.control(dict(action='test', event=event, volume=35))
                r._tick(0.)
            played = [clip.pcm for clip, volume in speaker.calls[-6:] if volume == 35]
            assert len(set(played[:3])) == len(set(played[3:])) == 3
            assert played[2] != played[3]
        assert not r.config.exists() and not r.live.last
        clip = read_clip(dest / 'A' / 'test.wav')
        write_wav(root / 'quiet.wav', clip, 35)
        assert int.from_bytes(read_clip(root / 'quiet.wav').pcm[:2], 'little') == 350

        r.control(dict(action='save', enabled=True, volume=40))
        r._tick(1.)
        panel.snapshot.update(phase='Joining')
        r._tick(3.)
        assert len(speaker.calls) == len(EVENTS)*6  # Preview never follows flight events.
        panel.snapshot.update(phase='Waiting', live=True)
        r._tick(4.)
        panel.snapshot.update(phase='Joining')
        r._tick(5.)
        r._tick(5.6)
        assert r.live.last.keys() == {'join'} and speaker.calls[-1][1] == 40
        panel.snapshot.update(phase='In Formation')
        r._tick(9.)
        r._tick(11.)
        assert 'formed' in r.live.last
        for start in (20., 40., 60., 80.):
            panel.snapshot.update(phase='Paused')
            r._tick(start)
            r._tick(start + .6)
            panel.snapshot.update(phase='In Formation')
            r._tick(start + 4)
            r._tick(start + 5)
            assert r.live.last['pause'] == r.live.last['resume']
        assert len(speaker.calls) == len(EVENTS)*6 + 10
        (dest / 'B' / 'left.wav').unlink()
        malformed = b'RIFF' + (36).to_bytes(4, 'little') + b'WAVEJUNK' + (80).to_bytes(4, 'little')
        (dest / 'C' / 'left.wav').write_bytes(malformed + bytes(36))
        assert r.status()['counts']['left'] == 1
        r.control(dict(action='test', event='left', volume=35))
        r._tick(90.)
        assert r.preview.last['left'] == 'A'
        (dest / 'A' / 'left.wav').unlink()
        r.control(dict(action='test', event='left', volume=35))
        r._tick(91.)
        assert len(speaker.calls) == len(EVENTS)*6 + 11 and r.status()['counts']['left'] == 0
        restored = Radio(panel, root, Speaker(), start=False)
        assert restored.options == dict(enabled=True, volume=40)
        restored.close()
        r.close()
        assert speaker.closed
    print('Passed all 102 radio takes, shuffle, preview, volume, settings and voice import checks.')


if __name__ == '__main__':
    run()
