"""Wingman 0.9.1. Local input identity check for a private two-player game."""
import csv
from datetime import datetime
from math import dist, isfinite
from pathlib import Path
import socket
import statistics, select
from collections import deque
import sys
import time

DEST = ('127.0.0.1', 5569)
OUT = Path(__file__).resolve().parent / 'run_v091'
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


PROMPTS = ['Leave controls centered', 'Hold A', 'Release A', 'Hold D', 'Release D']
PASS = 'Input sequence matched'


def probe(data):
    fields = data.decode('ascii').split('|')
    if len(fields)!=17 or fields[0]!='WM3':
        raise ValueError('missing local flight')
    roll = number(fields[15])
    if abs(roll)>1.01:
        raise ValueError('invalid axis')
    return number(fields[2]),tuple(map(number,fields[3:6])),roll


class Check:
    def __init__(self):
        self.key = self.tag = self.start = self.held = self.last = None
        self.stage = 0
        self.rows = []
        self.status = 'Waiting for both plugins'
        self.last_pair = self.last_probe = None

    def reset(self,why):
        self.stage = 0
        self.held = self.last = None
        self.status = why

    def update(self,r,local):
        t,p,roll = local
        game = r['game_s']
        if self.key is not None and self.key!=identity(r):
            return 'Stopped. Plane IDs or markers changed. Restart after both spawn.'
        if self.last is not None:
            if game < self.last:
                return 'Stopped. Game clock reset.'
            if game==self.last:
                return
            if game-self.last>.25:
                self.reset('Gap in samples. Repeat A and D.')
        if abs(t-game)>.060 or r['source']!='network':
            self.reset('Waiting for network tracks within 60 ms of the Probe')
            return
        errors = {k:dist(pos(r,k),p) for k in TAGS}
        tag,other = sorted(TAGS,key=errors.get)
        if errors[tag]>.75 or errors[other]<5:
            self.reset('No unique parked match. Park at least 10 m apart.')
            return
        if self.tag is not None and self.tag!=tag:
            return 'Stopped. The local track changed.'
        if r[other+'_flag']!='unknown':
            return 'Stopped. A local marker conflicts with the matched track.'
        if self.tag is None:
            self.tag, self.key, self.start = tag,identity(r),pos(r,tag)
        if dist(pos(r,tag),self.start)>1:
            return 'Stopped. Windows aircraft moved more than one meter. Park and retry.'
        self.last = game
        self.status = 'Track '+tag.upper()+' matches the Probe. '+PROMPTS[self.stage]
        ok = (abs(roll)<.04,roll<-.08,abs(roll)<.04,roll>.08,abs(roll)<.04)[self.stage]
        if not ok:
            self.held = None
        elif self.held is None:
            self.held = game
        elif game-self.held >= (.4 if self.stage==0 else .12):
            self.held = None
            self.stage += 1
            if self.stage<len(PROMPTS):
                self.status='Track '+tag.upper()+' matches the Probe. '+PROMPTS[self.stage]
        self.rows.append(dict(game_s=game,seq=r['seq'],a_id=r['a_id'],b_id=r['b_id'],
                              a_flag=r['a_flag'],b_flag=r['b_flag'],matched=tag.upper(),
                              probe_delta_ms=round((t-game)*1000,3),a_error_m=round(errors['a'],5),
                              b_error_m=round(errors['b'],5),roll=roll,stage=self.stage))
        if self.stage==len(PROMPTS):
            return PASS

    def report(self,reason):
        lines=['Wingman 0.9.1 | parked identity check | read only',reason]
        if reason==PASS:
            lines.append('Windows '+self.tag.upper()+' / other aircraft '+('B' if self.tag=='a' else 'A'))
            lines.append('Evidence: stable position match and neutral / left / neutral / right / neutral on the local game axis.')
            lines.append('Applies only to these aircraft instances with the Mac controls untouched. Recheck after respawning.')
        else:
            lines.extend(['Identity unresolved. Last step: '+self.status,
                          'Probe packets received: '+str(self.last_probe is not None),
                          'Pair plugin replies received: '+str(self.last_pair is not None)])
        if self.rows:
            times=[abs(r['probe_delta_ms']) for r in self.rows]
            lines.append(f'{len(times)} matched samples | median absolute clock difference {statistics.median(times):.1f} ms')
            lines.append('Largest matched position difference %.3f m' % max(r[self.tag+'_error_m'] for r in self.rows))
            lines.append('Game roll axis range %.3f to %.3f' % (min(r['roll'] for r in self.rows),max(r['roll'] for r in self.rows)))
        return '\n'.join(lines)+'\n'

    def save(self,reason,folder):
        folder.mkdir(parents=True,exist_ok=True)
        stem=folder/datetime.now().strftime('identity-%Y%m%d-%H%M%S-%f')
        text=self.report(reason)
        stem.with_suffix('.txt').write_text(text,encoding='utf-8')
        if self.rows:
            with stem.with_suffix('.csv').open('w',newline='',encoding='utf-8') as f:
                writer=csv.DictWriter(f,fieldnames=self.rows[0].keys())
                writer.writeheader()
                writer.writerows(self.rows)
        print('\n'+text+'Saved in',folder)


def run(dest=DEST,probe_port=5563,timeout=60,folder=OUT):
    check=Check()
    pairs,probes=deque(maxlen=15),deque(maxlen=15)
    start=time.monotonic()
    ping=notice=0
    reason=None
    print('Wingman 0.9.1 | No keyboard access or flight commands')
    print('Keep both planes parked. Leave Mac controls alone. Focus the Windows game.')
    print('Wait 4 seconds. Hold A for 1 second, release for 1 second, hold D for 1 second, then release.')
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as pair, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as local:
            pair.bind(('127.0.0.1',0))
            local.bind(('127.0.0.1',probe_port))
            while not reason:
                now=time.monotonic()-start
                if now>=timeout:
                    reason='Timed out. Check both plugins and repeat the input sequence.'
                    break
                if now>=ping:
                    pair.sendto(b'WM9-READ',dest)
                    ping=now+.5
                if now>=notice:
                    print(f'{now:4.0f}s  {check.status}')
                    notice=now+1
                for s in select.select([pair,local],[],[],.05)[0]:
                    try:
                        data,addr=s.recvfrom(4096)
                        if s==pair and addr==dest:
                            check.last_pair=now
                            r=decode(data)
                            if isinstance(r,str):
                                if check.key is not None:
                                    reason='Stopped. '+r
                                    break
                                check.reset(r)
                                pairs.clear()
                            else:
                                pairs.append(r)
                        elif s==local and addr[0]=='127.0.0.1':
                            check.last_probe=now
                            probes.append(probe(data))
                    except (ValueError,ConnectionResetError,ConnectionRefusedError):
                        check.reset('Waiting for valid samples from both plugins')
                        pairs.clear()
                        probes.clear()
                if reason:
                    break
                if check.key and any(now-last>.6 for last in (check.last_probe,check.last_pair)):
                    reason='Stopped. One telemetry stream went quiet.'
                    break
                while pairs and probes and probes[-1][0]>=pairs[0]['game_s']:
                    row=pairs.popleft()
                    closest=min(probes,key=lambda x:abs(x[0]-row['game_s']))
                    reason=check.update(row,closest)
                    if reason:
                        break
    except KeyboardInterrupt:
        reason='Stopped by user.'
    except OSError as e:
        reason='Socket error. Close other Wingman recorders and retry. '+str(e)
    check.save(reason,folder)
    return reason


def test():
    def sample(n,tag='a',swap=False):
        loc='1|2|3|0|0|0'
        far='101|2|3|0|0|0'
        a,b=(loc,far) if tag=='a' else (far,loc)
        return decode(f'WM9|{n}|{n*.04}|{n*.04}|network|2|2|2|-2|{"hint" if tag=="a" else "unknown"}|{a}|{5 if swap else 4}|{"hint" if tag=="b" else "unknown"}|{b}'.encode())
    def axis(n,roll):
        return probe(f'WM3|{n}|{n*.04+.01}|1|2|3|0|0|0|2|0|0|0|0|0|{roll}|0'.encode())
    for tag in TAGS:
        for pattern,expected in [([0,-.35,0,.35,0],PASS),([0,.35,0,-.35,0],None),([0]*5,None)]:
            c=Check()
            for n in range(90):
                result=c.update(sample(n,tag),axis(n,pattern[n//18]))
                if result:break
            assert result==expected and c.tag==tag
    c=Check()
    c.update(sample(0),axis(0,0))
    assert 'IDs' in c.update(sample(1,swap=True),axis(1,0))
    c=Check()
    c.update(sample(0),axis(10,0))
    assert c.tag is None
    row=sample(0)
    row['b_x']=2
    c.update(row,axis(0,0))
    assert c.tag is None
    row=sample(0)
    row['b_flag']='local'
    assert 'conflicts' in c.update(row,axis(0,0))
    print('Offline identity tests passed for both track orders, stale samples, ambiguous positions, changed IDs and input order.')


if __name__=='__main__':
    if sys.argv[1:]==['--test']:
        test()
    else:
        run()
