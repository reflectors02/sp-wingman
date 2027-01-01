"""Read-only radio observer. No game input, formation commands or panel endpoints."""
from collections import deque
from dataclasses import dataclass
from datetime import datetime
import csv
import math
from pathlib import Path
import re
import socket

SIGNALS = ('127.0.0.1', 5579)
# Names are also an allowlist for incoming messages and WAV lookups.
LOCAL = ('damage', 'destroyed', 'guns', 'missile', 'rocket', 'bomb', 'lock', 'locked',
         'incoming', 'empty', 'takeoff', 'landed', 'gear_up', 'fuel_low', 'high_g', 'terrain')
LEADER = {'damage': 'leader_damage', 'destroyed': 'leader_destroyed',
          'locked': 'leader_locked', 'incoming': 'leader_incoming',
          **dict.fromkeys(('guns', 'missile', 'rocket', 'bomb'), 'leader_fire')}
MOTION = ('bank', 'dive', 'traffic')
EXTRA = LOCAL + MOTION + tuple(dict.fromkeys(LEADER.values()))
WIRE = frozenset((*LOCAL, 'trigger', 'status'))
PACKET = re.compile(r'WME1\|([a-f0-9]{32})\|([0-9]{1,12})\|([1-9][0-9]{0,9})\|([a-z_]{2,20})\|([a-zA-Z0-9_=.,:+-]{0,300})')

@dataclass(frozen=True)
class Sample:
    """A single accepted WMA1 report shared by reference with the audio thread."""
    at: float
    epoch: str
    local: int
    leader: int
    frame: object
    planes: dict
    roles: dict

    @property
    def binding(self):
        return self.epoch, self.local, self.leader

    def approaching(self):
        # A third, positively marked remote closing from the leader's rear
        # quarter. No assumptions about allegiance, intent or cockpit heading.
        if not self.leader or self.leader not in self.planes:
            return set()
        _, _, p, v = self.planes[self.leader]
        if v is None or math.hypot(v[0], v[2]) < 30:
            return set()
        nearby = set()
        for key, (_, _, pos, vel) in self.planes.items():
            if (key in (self.local, self.leader) or self.roles.get(key) != 'remote'
                    or vel is None):
                continue
            dx, dy, dz = (b-a for a,b in zip(p, pos))
            d = math.hypot(dx, dy, dz)
            if not 10 <= d <= 800 or abs(dy) > 200:
                continue
            along = -(dx*v[0] + dz*v[2]) / math.hypot(v[0], v[2])
            if along <= 0 or along < .8 * math.hypot(dx, dz):
                continue
            closing = sum((a-b)*x for a,b,x in zip(v,vel,(dx,dy,dz))) / d
            if closing >= 12:
                nearby.add(key)
        return nearby


class Motion:
    def __init__(self):
        self.last = None
        self.since = {}
        self.called = set()

    def update(self, sample):
        f = sample.frame
        if self.last:
            if f.seq == self.last.seq:
                return []
            if not 0 < f.game - self.last.game <= .45 or f.seq <= self.last.seq:
                self.since.clear()
                self.called.clear()
        self.last = f
        events = []
        # Enter after a sustained excursion. Require recovery to rearm.
        for key, value, enter, leave in (('bank', abs(f.bank), 60, 45), ('dive', -f.vy, 25, 12)):
            if value < leave:
                self.called.discard(key)
            if value < enter:
                self.since.pop(key, None)
            elif key not in self.called and f.game - self.since.setdefault(key, f.game) >= 1.:
                events.append(key)
                self.called.add(key)
        approaching = sample.approaching()
        for k in tuple(self.since):
            if type(k) is int and k not in approaching:
                self.since.pop(k)
                self.called.discard(k)
        for k in approaching:
            if k not in self.called and f.game - self.since.setdefault(k, f.game) >= .6:
                self.called.add(k)
                if 'traffic' not in events:
                    events.append('traffic')
        return events


def parse(data, binding, last):
    if len(data) > 400:
        return
    m = PACKET.fullmatch(data.decode('ascii', 'replace'))
    if not m:
        return
    epoch, seq, craft, kind, detail = m.groups()
    seq, craft = int(seq), int(craft)
    if epoch != binding[0] or craft not in binding[1:] or seq <= last or kind not in WIRE:
        return
    return seq, 'windows' if craft == binding[1] else 'leader', kind, detail


class Observer:
    """Run only on the radio thread. RADIO_TEST writes a local, name-free trace."""
    def __init__(self, home, diagnostic=False):
        self.home = Path(home)
        self.diagnostic = diagnostic
        self.sock = self.binding = self.file = self.started = None
        self.motion = Motion()
        self.recent = deque(maxlen=6)
        self.last = 0
        self.ping = self.retry = self.poll_at = 0.
        self.heartbeat = {}
        self.caps = {}
        self.log_error = ''
        self.message = 'Waiting for the Windows aircraft.' if diagnostic else 'Observer idle.'

    def _record(self, now, role, kind, detail=''):
        if role != 'session' and kind != 'status':
            self.recent.appendleft((role,kind))
        if not self.diagnostic or self.log_error:
            return
        try:
            if not self.file:
                folder = self.home / 'runs'
                folder.mkdir(exist_ok=True)
                name = datetime.now().strftime('radio-%Y%m%d-%H%M%S-%f.csv')
                self.file = (folder / name).open('x', newline='', encoding='utf8')
                self.writer = csv.writer(self.file)
                self.writer.writerow(('elapsed_s','aircraft','event','detail'))
                self.started = now
            # Never allow a CSV cell to become a spreadsheet formula.
            if detail.startswith(('=', '+', '-', '@')):
                detail = "'" + detail
            self.writer.writerow((f'{now-self.started:.3f}', role, kind, detail))
            self.file.flush()
        except OSError:
            self.log_error = 'Could not write the radio log. Check the runs folder.'

    def _disconnect(self):
        if self.sock:
            self.sock.close()
        self.sock = self.binding = None
        self.heartbeat.clear()
        self.caps.clear()
        self.motion = Motion()
        self.ping = self.retry = 0.

    def close(self):
        self._disconnect()
        if self.file:
            self.file.close()
            self.file = None

    def _read(self, now, calls, final=False):
        # Drop oversized/malformed data and bound work after packet storms.
        for _ in range(96):
            try:
                raw, addr = self.sock.recvfrom(512)
            except (BlockingIOError, ConnectionResetError, ConnectionRefusedError):
                break
            if addr != SIGNALS:
                continue
            event = parse(raw, self.binding, self.last)
            if not event:
                continue
            self.last, role, kind, detail = event
            if final and kind != 'destroyed':
                continue
            self.heartbeat[role] = now
            if kind == 'status':
                if self.caps.get(role) != detail:
                    self.caps[role] = detail
                    self._record(now, role, kind, detail)
                continue
            self._record(now, role, kind, detail)
            if role == 'leader':
                call = LEADER.get(kind)
            else:
                call = kind if kind in LOCAL else None
            if call:
                calls.append(call)

    def poll(self, now, sample, active, paused=False):
        calls = []
        # Dispose of the socket on timeout rather than replay old datagrams.
        overdue = now - self.poll_at > .55
        self.poll_at = now
        if not active or paused or not sample or not -.02 <= now-sample.at < .4:
            if self.binding:
                if active and not paused and not overdue and self.sock:
                    # The final kill event can precede removal by one frame.
                    try:
                        self._read(now, calls, final=True)
                    except OSError:
                        pass
                self._record(now,'session','detached')
                self._disconnect()
            self.message = ('Observer idle.' if not active else 'Paused.' if paused else
                            'Waiting for a fresh Windows aircraft.')
            return calls
        if overdue or self.binding != sample.binding:
            if (self.sock and not overdue and self.binding[:2] == sample.binding[:2]
                    and self.binding[2] and not sample.leader):
                try:
                    self._read(now, calls, final=True)
                except OSError:
                    pass
            previous = self.binding
            # WME1 has one active reader. Preserve the UDP endpoint on a
            # leader switch, or the old reader's 1.5 s lease blocks the new one.
            if previous and previous[:2] == sample.binding[:2] and not overdue:
                self.heartbeat.pop('leader', None)
                self.caps.pop('leader', None)
                self.motion = Motion()
                self.ping = 0.
            else:
                self._disconnect()
            self.binding = sample.binding
            if previous is None or previous[0] != sample.epoch:
                self.last = 0
            self._record(now,'session','watching','windows,leader' if sample.leader else 'windows')
            self.connected_at = now
        for kind in self.motion.update(sample):
            self._record(now, 'windows' if kind != 'traffic' else 'leader', kind)
            calls.append(kind)
        if now >= self.retry:
            try:
                if self.sock is None:
                    self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    self.sock.bind(('127.0.0.1', 0))
                    self.sock.setblocking(False)
                if now >= self.ping:
                    msg = 'WME1-READ|%s|%d|%d' % self.binding
                    self.sock.sendto(msg.encode('ascii'), SIGNALS)
                    self.ping = now + .4
                self._read(now, calls)
            except OSError:
                if self.sock:
                    self.sock.close()
                self.sock = None
                self.retry = now + 1.
        if now - self.heartbeat.get('windows', -100.) > 2.8:
            self.message = ('Checking the event plugin…' if now-self.connected_at < 3. else
                            'Motion only. Close SP2 and rerun SETUP_ACCOUNTS.cmd for events.')
        elif not sample.leader:
            self.message = 'Windows connected. Select a leader to check both aircraft.'
        elif now - self.heartbeat.get('leader', -100.) > 2.8:
            self.message = 'Windows connected. Waiting for leader events.'
        else:
            self.message = 'Observing Windows and the selected leader.'
        return calls

    def status(self):
        return dict(message=self.message, recent=list(self.recent), capabilities=self.caps.copy(),
                    diagnostic=self.diagnostic, error=self.log_error,
                    log=Path(self.file.name).name if self.file else '')
