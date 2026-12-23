"""Wingman 0.9. Windows-side read-only SimplePlanes 2 pair check."""
import csv
from datetime import datetime
from math import dist, isfinite
from pathlib import Path
import socket
import statistics
import sys
import time

DEST = ('127.0.0.1', 5569)
OUT = Path(__file__).resolve().parent / 'run_v9'
WHY = dict(PAIR='Need exactly two active planes with consistent links',
           PAUSE='Resume the game', POSITION='GlobalPosition unavailable on at least one plane',
           ERROR='Game scan failed. Check BepInEx LogOutput.log')
TAGS = ('a','b')


def number(value):
    x = float(value)
    if not isfinite(x) or abs(x) > 1e12:
        raise ValueError('invalid measurement')
    return x


def decode(data):
    p = data.decode('ascii').split('|')
    if len(p)==5 and p[0]=='WAIT9' and p[1] in WHY:
        n, linked, count = map(int, p[2:])
        return f'{WHY[p[1]]} | network {n}, linked {linked}, aircraft {count}'
    if len(p)!=24 or p[0]!='WM9':
        raise ValueError('format')
    n, linked, count = map(int, p[5:8])
    if count!=2 or not (0<=n==linked<=2) or p[4]!=('network' if linked==2 else 'candidate'):
        raise ValueError('uncertain pair')
    row = dict(seq=int(p[1]),game_s=number(p[2]),unity_s=number(p[3]),source=p[4],
               network=n,linked=linked,aircraft=count)
    for tag,i in zip(TAGS,(8,16)):
        row[tag+'_id'] = int(p[i])
        if p[i+1] not in ('local','hint','unknown'):
            raise ValueError('flag')
        row[tag+'_flag'] = p[i+1]
        for j,key in enumerate(('x','y','z','vx','vy','vz')):
            s = p[i+2+j]
            row[tag+'_'+key] = None if j>=3 and not s else number(s)
    if row['a_id']>=row['b_id'] or min(row['seq'], row['game_s'], row['unity_s'])<0:
        raise ValueError('identity or time')
    row['separation_m'] = dist(pos(row,'a'),pos(row,'b'))
    return row


def pos(r,k):
    return tuple(r[k+'_'+axis] for axis in 'xyz')


def identity(r):
    return tuple(r[k] for k in ('a_id','b_id','a_flag','b_flag','network','source'))


class Capture:
    def __init__(self, duration=30):
        self.duration = duration
        self.rows = []
        self.moved = None
        self.bad = 0
        self.last = 'Waiting for WingmanPair. Keep the Windows game in focus.'
        self.events = []

    def note(self,elapsed,status):
        if self.last != status:
            self.events.append(f'{elapsed:.1f}s  {status}')
        self.last = status

    def accept(self, data, elapsed):
        try:
            r = decode(data)
        except ValueError:
            self.bad += 1
            return
        if isinstance(r,str):
            self.note(elapsed,r)
            if self.rows:
                return 'Interrupted. Pair lost or paused.'
            return
        if self.rows:
            prev = self.rows[-1]
            if identity(r)!=identity(prev):
                return 'Interrupted. Aircraft or local markers changed. Run again after both spawn.'
            if r['unity_s'] < prev['unity_s'] or r['game_s'] < prev['game_s']:
                return 'Interrupted. Game clock reset.'
            if r['seq']<=prev['seq'] or r['unity_s']==prev['unity_s']:
                self.bad += 1
                return
            if elapsed-prev['received_s']>2 or r['unity_s']-prev['unity_s']>2:
                return 'Interrupted. More than two seconds between samples.'
        else:
            self.note(elapsed,'Pair acquired. Leave Windows parked and move the Mac plane.')
        r['received_s'] = round(elapsed,6)
        self.rows.append(r)
        for k in TAGS:
            r[k+'_offset_m'] = dist(pos(r,k),pos(self.rows[0],k))
        if self.moved is None and max(r['a_offset_m'],r['b_offset_m'])>=5:
            self.moved = r['unity_s']
            self.note(elapsed,'Motion detected. Recording.')
        if self.moved is not None and r['unity_s']-self.moved>=self.duration:
            return 'Capture complete'

    def status(self):
        if not self.rows:
            return self.last
        r = self.rows[-1]
        text = f"Gap {r['separation_m']:.1f} m | moved A {r['a_offset_m']:.1f} m, B {r['b_offset_m']:.1f} m"
        if self.moved is None:
            return text+' | move the Mac plane at least 5 m'
        return text+f" | {max(0,self.duration-r['unity_s']+self.moved):.0f} s left"

    def report(self, reason):
        rows = self.rows
        lines = ['Wingman 0.9  /  SimplePlanes 2  /  Windows observations only',reason,
                 f'{len(rows)} paired samples, {self.bad} rejected packets']
        if not rows:
            if not self.events:
                lines.append('No valid reply. Check that Wingman Pair loaded in BepInEx LogOutput.log and the Windows game stayed in focus.')
            return '\n'.join(lines+self.events[-10:])+'\n'
        a,z = rows[0],rows[-1]
        dt = z['unity_s']-a['unity_s']
        games = z['game_s']-a['game_s']
        gaps = [q['unity_s']-p['unity_s'] for p,q in zip(rows,rows[1:])]
        sep = [r['separation_m'] for r in rows]
        lines.extend([f"Source {a['source']} | network {a['network']}, linked {a['linked']}, aircraft {a['aircraft']}",
                      f"Local markers  A {a['a_flag']}, B {a['b_flag']}",
                      f'Windows Unity time {dt:.2f} s | game time {games:.2f} s',
                      f'3D separation {min(sep):.2f} to {max(sep):.2f} m'])
        if gaps:
            lines.append(f'{len(gaps)/dt:.1f} pairs/s | median interval {1000*statistics.median(gaps):.1f} ms | max {1000*max(gaps):.1f} ms')
            lines.append(f"Skipped sequence numbers {z['seq']-a['seq']-len(gaps)}")
        offsets = {}
        for k in TAGS:
            offsets[k] = max(r[k+'_offset_m'] for r in rows)
            steps = [dist(pos(p,k),pos(q,k)) for p,q in zip(rows,rows[1:])]
            changes = [r['unity_s'] for r,s in zip(rows[1:],steps) if s>=0.01]
            change_gaps = [j-i for i,j in zip(changes,changes[1:])]
            v = sum(all(r[k+'_v'+c] is not None for c in 'xyz') for r in rows)
            lines.append(f"{k.upper()}  max displacement {offsets[k]:.2f} m | max step {max(steps,default=0):.2f} m | velocity available {v}/{len(rows)}")
            if change_gaps:
                lines.append(f"   {len(changes)} position changes >=1 cm | median spacing {statistics.median(change_gaps)*1000:.1f} ms | max {max(change_gaps)*1000:.1f} ms (includes stops)")
            else:
                lines.append(f'   {len(changes)} position changes >=1 cm')
        still,moving = sorted(TAGS,key=offsets.get)
        if offsets[still]<=3 and offsets[moving]>=10:
            lines.append(f'Parked Windows / moving Mac assumption suggests Windows {still.upper()}, Mac {moving.upper()}.')
            if a[still+'_flag']=='local' and a[moving+'_flag']=='unknown' and a['source']=='network':
                lines.append('Local-player marker agrees with movement.')
            elif a[moving+'_flag']!='unknown':
                lines.append('CHECK: local marker on moving aircraft. Roles unresolved.')
            else:
                lines.append('Roles provisional. No unique network local-player confirmation.')
        else:
            lines.append('Roles unresolved. Keep Windows still and move only the Mac plane 20 m or more.')
        lines.extend(['Both tracks sampled in one Windows frame. This cannot measure Mac-to-PC latency.',
                      'No control output. Timing includes game interpolation and any stops.','']+self.events[-12:])
        return '\n'.join(lines)+'\n'

    def save(self,reason,folder):
        folder.mkdir(parents=True,exist_ok=True)
        stem = folder / datetime.now().strftime('pair-%Y%m%d-%H%M%S-%f')
        summary = self.report(reason)
        stem.with_suffix('.txt').write_text(summary,encoding='utf-8')
        if self.rows:
            with stem.with_suffix('.csv').open('w',newline='',encoding='utf-8') as f:
                writer = csv.DictWriter(f,fieldnames=self.rows[0].keys())
                writer.writeheader()
                writer.writerows(self.rows)
        print('\n'+summary+'Saved in',folder)


def collect(duration=30, wait=120, dest=DEST, folder=OUT):
    c = Capture(duration)
    print('Wingman 0.9 | Private pair test | Read only | Ctrl+C saves and exits')
    print('Return to the Windows game now. Park Windows and move only the Mac plane.')
    start = time.monotonic()
    next_ping = next_print = 0
    reason = None
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
            s.bind(('127.0.0.1',0))
            s.settimeout(.1)
            while not reason:
                now = time.monotonic()-start
                if c.rows and now-c.rows[-1]['received_s']>2:
                    reason = 'Interrupted. No paired samples for two seconds.'
                    break
                if c.moved is None and now>=wait:
                    reason = 'Timed out waiting for a moving pair.'
                    break
                if now>=wait+duration+5:
                    reason = 'Timed out during capture.'
                    break
                if now>=next_ping:
                    s.sendto(b'WM9-READ',dest)
                    next_ping = now+.5
                if now>=next_print:
                    print(f'{now:5.1f}s  '+c.status())
                    next_print = now+2
                try:
                    data,addr = s.recvfrom(4096)
                except (socket.timeout,ConnectionResetError,ConnectionRefusedError):
                    continue
                if addr==dest:
                    reason = c.accept(data,time.monotonic()-start)
    except KeyboardInterrupt:
        reason = 'Stopped by user.'
    except OSError as exc:
        reason = 'Socket error. '+str(exc)
    c.save(reason,folder)
    return c,reason


def selftest():
    import tempfile
    import threading

    def sample(i,b=20,tag='unknown'):
        return f'WM9|{i+1}|{i*.05}|{i*.05}|network|2|2|2|-4|local|1|2|3|0|0|0|{b}|{tag}|{50+i*2}|2|3|40||'.encode()

    c = Capture()
    assert 'aircraft 1' in decode(b'WAIT9|PAIR|1|1|1')
    for bad in (b'',sample(1,-4),sample(2).replace(b'|54|',b'|nan|'),sample(2).replace(b'|2|2|2|',b'|3|3|3|'),b'\xff'):
        c.accept(bad,0)
    assert c.bad==5 and not c.rows
    for i in range(604):
        result = c.accept(sample(i),i*.05)
        if i<603:
            assert result is None
    assert result=='Capture complete' and abs(c.moved-.15)<1e-6
    assert 'agrees with movement' in c.report(result)
    assert 'changed' in c.accept(sample(604,21),30.2)
    assert 'changed' in c.accept(sample(604,tag='local'),30.2)
    assert 'lost' in c.accept(b'WAIT9|PAIR|1|1|1',30.2)
    assert 'two seconds' in c.accept(sample(650),32.5)
    assert 'clock reset' in c.accept(sample(2),30.25)
    c = Capture()
    c.accept(sample(1),0)
    c.accept(sample(1),.01)
    assert c.bad==1 and 'unresolved' in c.report('test')
    c.accept(sample(4),.15)
    assert 'Skipped sequence numbers 2' in c.report('test')
    with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as tx:
        tx.bind(('127.0.0.1',0))
        tx.settimeout(3)
        def game():
            data,peer = tx.recvfrom(128)
            assert data==b'WM9-READ'
            tx.sendto(b'WAIT9|PAIR|1|1|1',peer)
            for i in range(12):
                tx.sendto(sample(i),peer)
                time.sleep(.02)
        worker = threading.Thread(target=game)
        worker.start()
        folder = Path(tmp)
        print('SIMULATED DATA ONLY')
        c,reason = collect(.25,3,tx.getsockname(),folder)
        worker.join()
        assert reason=='Capture complete'
        with next(folder.glob('*.csv')).open() as f:
            assert len(list(csv.DictReader(f)))==len(c.rows)
        assert 'Windows A, Mac B' in next(folder.glob('*.txt')).read_text()
    print('Offline checks passed. The game plugin still needs an in-game test.')


if __name__=='__main__':
    if sys.argv[1:]==['--test']:
        selftest()
    else:
        collect()
