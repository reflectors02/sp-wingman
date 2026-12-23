"""Combine only matching loopback WM3 and WM9 samples from the same Windows game."""
import math
from math import dist,isfinite
from dataclasses import replace, dataclass
from collections import deque
from follower import Observation
from hold import Frame, wrap

DEST = ('127.0.0.1', 5569)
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


@dataclass
class Match:
    frame:Frame
    key:tuple
    other:tuple
    velocity:tuple
    error:float
    skew:float
    separation:float
    probe_seq:int

    @property
    def label(self):
        return 'Windows track '+self.key[-1].upper()+' / Mac '+('B' if self.key[-1]=='a' else 'A')


def match(r,s):
    if r['source']!='network':
        raise ValueError('Need two linked network aircraft')
    dt=r['game_s']-s.game
    if abs(dt)>.06:
        raise ValueError('Probe and Pair timestamps differ by over 60 ms')
    predicted=(s.x+s.vx*dt,s.y+s.vy*dt,s.z+s.vz*dt)
    errors={k:dist(predicted,pos(r,k)) for k in TAGS}
    local,other=sorted(TAGS,key=errors.get)
    if errors[local]>2.5 or errors[other]<8:
        raise ValueError('No unique match with the Windows Probe')
    if r[local+'_flag'] not in ('local','hint') or r[other+'_flag']!='unknown':
        raise ValueError('Local marker missing or conflicting')
    v=tuple(r[local+'_v'+k] for k in 'xyz')
    w=tuple(r[other+'_v'+k] for k in 'xyz')
    if None in v+w or dist(v,(s.vx,s.vy,s.vz))>6:
        raise ValueError('Missing or inconsistent velocity')
    x,y,z=pos(r,local)
    # Use same-frame positions and velocities, nearest Probe attitude and axes.
    aligned=replace(s,seq=r['seq'],game=r['game_s'],x=x,y=y,z=z,
                    vx=v[0],vy=v[1],vz=v[2],altitude=s.altitude+y-s.y)
    return Match(aligned,identity(r)+(local,),pos(r,other),w,errors[local],
                 dt,r['separation_m'],s.seq)


class Sync:
    def __init__(self):
        self.probes=deque(maxlen=16)
        self.pairs=deque(maxlen=16)
        self.sender=None

    def feed(self,is_pair,data,src,now):
        if is_pair:
            if src!=DEST:return
            r=decode(data)
            if isinstance(r,str):raise ValueError(r)
            self.pairs.append((r,now))
        else:
            if src[0]!='127.0.0.1':return
            s=Frame.parse(data)
            if self.sender is not None and src!=self.sender:
                raise ValueError('Probe sender changed')
            self.sender=src
            self.probes.append((s,now))
        while self.probes and self.pairs:
            r,at=self.pairs[0]
            if self.probes[-1][0].game<r['game_s']-.00001:
                if now-at>.12:raise ValueError('Late Probe stream')
                break
            self.pairs.popleft()
            frame,ts=min(self.probes,key=lambda q:abs(q[0].game-r['game_s']))
            if now-min(at,ts)>.15:raise ValueError('Telemetry backlog')
            if frame.game-r['game_s']>.06 and len(self.probes)==1:continue
            yield match(r,frame),at


def course(v):
    return math.degrees(math.atan2(v[0],v[2]))%360


class Track:
    def __init__(self):
        self.path=deque()
        self.raw=None
        self.last=None
        self.distance=0.
        self.adjust=0.
        self.still=0.
        self.ready_since=None
        self.reason='Waiting for moving leader'
        self.trail=0.

    def push(self,m,following=False):
        p,v=m.other,m.velocity
        t=m.frame.game
        spd=math.hypot(v[0],v[2])
        q=p
        if self.raw is not None:
            t0,p0,v0=self.raw
            dt=t-t0
            if not 0<dt<=.20:raise ValueError('Remote clock gap')
            # Reject raw jumps and freezes BEFORE smoothing.
            pred=tuple(a+.5*(b+c)*dt for a,b,c in zip(p0,v0,v))
            if dist(p,pred)>max(6.,.055*spd) or dist(v,v0)>15:
                raise ValueError('Remote position or velocity jumped')
            self.still=self.still+dt if spd>35 and dist(p,p0)<.01 else 0.
            if self.still>.12:raise ValueError('Remote position frozen')
            q=tuple(x+(old+.5*(b+c)*dt-x)*math.exp(-dt/.2)
                    for x,old,b,c in zip(p,self.filtered,v0,v))
            if dist(q,p)>max(5.,.05*spd):raise ValueError('Unstable remote position')
        self.adjust=dist((q[0],q[2]),(p[0],p[2]))
        self.raw=t,p,v
        self.filtered=q
        obs=Observation(t,q[0],q[2],q[1]+m.frame.altitude-m.frame.y,course(v),spd)
        if spd<40:
            self.path.clear()
            self.distance=0.
        else:
            if self.path:
                prev=self.path[-1][1]
                ds=math.hypot(obs.x-prev.x,obs.z-prev.z)
                self.distance+=ds
            self.path.append((self.distance,obs))
            while len(self.path)>2 and t-self.path[0][1].t>14:self.path.popleft()
        self.last=obs
        if following:
            if spd<55 or spd>225:raise ValueError('Leader outside follow speed range')
            if abs(v[1])>18:raise ValueError('Leader vertical speed exceeds follow limit')
            return
        self.reason=self.check(m)
        if self.reason:self.ready_since=None
        elif self.ready_since is None:self.ready_since=t

    def check(self,m):
        s=m.frame
        o=self.last
        if o.speed<60:return 'Mac needs to be flying'
        a=math.radians(o.course)
        dx,dz=o.x-s.x,o.z-s.z
        ahead=dx*math.sin(a)+dz*math.cos(a)
        side=dx*math.cos(a)-dz*math.sin(a)
        if not 100<=ahead<=600:return f'Mac needs to be 100-600 m ahead (now {ahead:.0f} m)'
        if abs(side)>90:return f'Line up paths (side offset {side:.0f} m)'
        if abs(o.altitude-s.altitude)>60:return 'Match heights within 60 m'
        if abs(wrap(o.course-course((s.vx,s.vy,s.vz))))>10:return 'Match courses within 10 deg'
        if not 250<=o.speed*3.6<=750:return 'Bring the Mac to 250-750 km/h'
        if abs(o.speed-math.hypot(s.vx,s.vz))>12:return 'Match speeds within 43 km/h'
        if abs(m.velocity[1])>7 or abs(s.vy)>7:return 'Both planes should level off'
        if not self.path or self.distance-self.path[0][0]<ahead+2:return 'Building Mac path'
        # Check the actual trail point, even if the present course looks aligned.
        for d,p in reversed(self.path):
            if self.distance-d>=ahead:
                if math.hypot(p.x-s.x,p.z-s.z)>100 or abs(p.altitude-s.altitude)>65:
                    return 'Fly straight to align the recorded path'
                if abs(wrap(p.course-s.heading))>12:return 'Wait for a straighter path'
                break
        self.trail=ahead
        return ''

    @property
    def ready(self):
        return self.ready_since is not None and self.last.t-self.ready_since>=1.
