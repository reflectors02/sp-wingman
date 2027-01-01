"""Offline event checks. Synthetic aircraft, WAV fixtures and no game input."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from check_radio import Speaker
from import_voices import install
from radio import Radio, write_wav
from radio_clips import Clip, EVENTS, TAKES
from radio_signals import LEADER, LOCAL, SIGNALS, Motion, Sample, Observer, parse

EPOCH = 'a' * 32


def sample(t, *, bank=0, vy=0, leader=2, x=0, z=-300, speed=120, extra='remote'):
    frame = SimpleNamespace(seq=int(t * 1000), game=t, bank=bank, vy=vy)
    data = {1: ((), '', (0, 0,-100), (0, 0,200)),
            2: ((), '', (0, 0,0), (0, 0,100)),
            3: ((), '', (x, 0,z), (0, 0,speed))}
    return Sample(t,EPOCH,1,leader,frame,data,{1:'local',2:'remote',3:extra})


def packet(seq, k, kind, detail='', epoch=EPOCH):
    return f'WME1|{epoch}|{seq}|{k}|{kind}|{detail}'.encode('ascii')


class Wire:
    def __init__(self):
        self.rows = []
        self.sent = []

    def bind(self, addr):
        assert addr == ('127.0.0.1',0)

    def setblocking(self, b):
        assert b is False

    def sendto(self, msg, addr):
        assert addr == SIGNALS
        self.sent.append(msg)

    def recvfrom(self, n):
        if not self.rows:
            raise BlockingIOError()
        return self.rows.pop(0)

    def put(self, *items):
        self.rows.extend((item, SIGNALS) for item in items)

    def close(self):
        self.rows.clear()


def motion():
    assert sample(1).approaching() == {3}
    for kw in (dict(leader=0), dict(z=10), dict(x=500), dict(z=-900),
               dict(extra='unknown'), dict(speed=101)):
        assert not sample(1, **kw).approaching()
    m = Motion()
    events = []
    for n in range(20):
        events.extend(m.update(sample(.2*n,bank=65,vy=-28)))
    assert events == ['traffic','bank','dive'], events
    assert not m.update(sample(4,bank=51,vy=-14))
    assert not m.update(sample(4.2,bank=67,vy=-30))
    assert not m.update(sample(4.4))
    events = []
    for n in range(24,33):
        events.extend(m.update(sample(.2*n,bank=-62)))
    assert events == ['bank']
    assert not m.update(sample(7.8,bank=61))
    assert not m.update(sample(8.1,bank=0))


def stream(home):
    wire = Wire()
    obs = Observer(home, diagnostic=True)
    binding = sample(1.).binding
    for raw in (b'bad',packet(2,1,'damage','*'),packet(2,1,'bad'),
                packet(3,1,'damage',epoch='b'*32),packet(4,3,'locked'),
                packet(1,2,'damage'),packet(2,1,'status','a'*301)):
        assert parse(raw, binding, 1) is None
    with patch('radio_signals.socket.socket',return_value=wire) as opens:
        assert obs.poll(1.,sample(1.),True) == []
        assert wire.sent == [f'WME1-READ|{EPOCH}|1|2'.encode()]
        wire.rows.append((packet(100,1,'damage'), ('127.0.0.1',5578)))
        wire.put(packet(1,1,'status','damage,trigger'), packet(2,2,'status','guns'),
                 packet(3,2,'trigger','FireGuns'), packet(4,2,'damage'),
                 packet(4,2,'damage'),packet(5,1,'damage'))
        assert obs.poll(1.1,sample(1.1),True)==['leader_damage','damage']
        assert 'selected leader' in obs.message
        assert obs.caps == dict(windows='damage,trigger',leader='guns')
        wire.put(*(packet(10+i,1,k) for i,k in enumerate(LOCAL)))
        assert obs.poll(1.2,sample(1.2),True) == list(LOCAL)
        wire.put(*(packet(40+i,2,k) for i,k in enumerate(LOCAL)))
        assert obs.poll(1.3,sample(1.3),True) == [LEADER[k] for k in LOCAL if k in LEADER]
        wire.put(packet(65,2,'destroyed'))
        assert obs.poll(1.4,sample(1.4,leader=0),True)==['leader_destroyed']
        assert opens.call_count == 1 and wire.sent[-1].endswith(b'|1|0')
        wire.put(packet(66,2,'damage'))
        assert not obs.poll(1.5,sample(1.5,leader=0),True)
        wire.put(packet(67,1,'bomb'))
        assert not obs.poll(1.6,sample(1.6),True,paused=True)
        assert obs.binding is None and not obs.sock
        assert not obs.poll(1.7,sample(1.7),True)
        wire.put(packet(68,1,'bomb'))
        assert not obs.poll(2.7,sample(2.7),True)
        assert not obs.poll(3.,sample(2.),True)
        assert not obs.poll(3.1,sample(3.1),False)
    obs.close()
    log = next((home/'runs').glob('radio-*.csv'))
    rows = list(csv.DictReader(log.read_text().splitlines()))
    assert any(x['aircraft']=='leader' and x['event']=='trigger' for x in rows)
    assert EPOCH not in log.read_text()


def audio(home):
    panel = SimpleNamespace(snapshot=dict(phase='Waiting',live=False), radio_test=True, radio_frame=sample(0))
    folder = home/'old'/'voices'/'Takes'/'A'
    folder.mkdir(parents=True)
    clip = Clip(8000,1,b'\0\0'*4000)
    write_wav(folder/'join.wav',clip,100)
    install(home/'old', home)
    folder = home/'new'/'Takes'/'B'
    folder.mkdir(parents=True)
    for key in ('bank','dive','damage','leader_incoming','leader_fire','guns'):
        write_wav(folder/(key+'.wav'),clip,100)
    install(home/'new', home)
    assert (home/'voices'/'Takes'/'A'/'join.wav').exists()
    install(home/'old',home)
    assert (home/'voices'/'Takes'/'B'/'guns.wav').exists()
    wire = Wire()
    speaker = Speaker()
    r = Radio(panel, home, speaker, start=False)

    def tick(t,*items):
        wire.put(*items)
        panel.radio_frame = sample(t,speed=100)
        r._tick(t)

    with patch('radio_signals.socket.socket',return_value=wire):
        tick(0.)
        tick(.1,packet(1,1,'damage'))
        assert r.observer.recent[0]==('windows','damage') and not speaker.calls
        r.control(dict(action='save',enabled=True,volume=25))
        tick(.2,packet(2,1,'trigger'))
        assert not speaker.calls
        tick(.3,packet(3,2,'guns'))
        assert 'leader_fire' in r.message.lower()
        tick(.4,packet(4,1,'damage'))
        assert 'Damage' in r.message
        tick(.5,packet(5,2,'incoming'))
        assert 'leader_incoming' in r.message.lower()
        tick(.6,packet(6,1,'guns'))
        tick(.9,packet(7,1,'damage'))
        tick(1.3,packet(8,1,'damage'))
        assert len(speaker.calls)==3
        tick(1.5,packet(9,1,'guns'))
        assert len(speaker.calls)==4
        assert r._signals(['bank'],3.)
        assert not r._signals(['dive'],7.)
        assert r._signals(['dive'],22.)
    r.close()
    assert speaker.closed


def run():
    root = Path(__file__).resolve().parent
    ui = (root/'radio.html').read_text(encoding='utf8')
    assert all(ui.count(f'<option value="{k}">') == 1 for k in EVENTS)
    assert len(EVENTS)*len(TAKES)==102
    motion()
    with TemporaryDirectory() as td:
        stream(Path(td))
        audio(Path(td))
    print('Passed combat event validation, leader attribution, motion, radio priority and pack merging.')


if __name__ == '__main__':
    run()
