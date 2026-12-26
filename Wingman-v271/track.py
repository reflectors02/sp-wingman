"""Read Wingman Direct or match the older Probe and Pair streams."""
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

class GamePaused(ValueError):
    """An explicit pause notification from the selected SP2 plugin."""


def number(value):
    x = float(value)
    if not isfinite(x) or abs(x) > 1e12:
        raise ValueError('invalid measurement')
    return x


def decode(data):
    p = data.decode('ascii').split('|')
    if len(p)==5 and p[0]=='WAIT9' and p[1] in WHY:
        n, linked, count = map(int, p[2:])
        if p[1]=='PAUSE':raise GamePaused('Game paused')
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
    leader_id:int=None
    unity_s:float=None
    roster_epoch:str=None

    @property
    def flight_key(self):
        # RosterSync already checked explicit local flags against the entire
        # roster. Unity name hints may change while the same planes load.
        # Legacy Pair and Direct still rely on their original flags.
        if self.roster_epoch is None:return self.key
        return (self.roster_epoch,self.key[0],self.key[1],self.key[-1])

    @property
    def flags(self):
        return f'Probe={self.key[-1].upper()} A={self.key[2]} B={self.key[3]}'

    @property
    def marked(self):
        mine,other=(self.key[2],self.key[3]) if self.key[-1]=='a' else (self.key[3],self.key[2])
        return other!='local' and (mine=='local' or (mine=='hint' and other=='unknown'))

    @property
    def label(self):
        if self.leader_id is not None:return 'Windows following aircraft #'+str(self.leader_id)
        return 'Windows track '+self.key[-1].upper()+' / Mac '+('B' if self.key[-1]=='a' else 'A')


def match(r,s):
    if r['source']!='network':
        raise ValueError('Need two linked network aircraft')
    dt=r['game_s']-s.game
    if abs(dt)>.06:
        raise ValueError('Probe and Pair timestamps differ by over 60 ms')
    predicted=(s.x+s.vx*dt,s.y+s.vy*dt,s.z+s.vz*dt)
    errors={k:dist(predicted,pos(r,k)) for k in TAGS}
    # A crossing plane may be close to the Probe position. Require a
    # unique position AND velocity match instead of a minimum distance.
    speeds={k:tuple(r[k+'_v'+j] for j in 'xyz') for k in TAGS}
    if any(None in v for v in speeds.values()):
        raise ValueError('Missing or inconsistent velocity')
    candidates=[k for k in TAGS if errors[k]<=2.5 and dist(speeds[k],(s.vx,s.vy,s.vz))<=6.]
    if len(candidates)!=1:
        raise ValueError('No unique match with the Windows Probe')
    local=candidates[0]
    other='b' if local=='a' else 'a'
    if r[other+'_flag']=='local':
        raise ValueError(f"ID CONFLICT: Probe={local.upper()} A={r['a_flag']} B={r['b_flag']}. Restart Windows game and spawn Windows first.")
    v,w=speeds[local],speeds[other]
    x,y,z=pos(r,local)
    # Use same-frame positions and velocities, nearest Probe attitude and axes.
    aligned=replace(s,seq=r['seq'],game=r['game_s'],x=x,y=y,z=z,
                    vx=v[0],vy=v[1],vz=v[2],altitude=s.altitude+y-s.y)
    return Match(aligned,identity(r)+(local,),pos(r,other),w,errors[local],
                 dt,r['separation_m'],s.seq,unity_s=r.get('unity_s'))


class Sync:
    destination=DEST
    parse=staticmethod(decode)

    def combine(self,r,frame,at):
        return match(r,frame)

    def __init__(self):
        self.probes=deque(maxlen=16)
        self.pairs=deque(maxlen=16)
        self.sender=None

    def feed(self,is_pair,data,src,now):
        if is_pair:
            if src!=self.destination:return
            r=self.parse(data)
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
            sample=self.combine(r,frame,at)
            if sample is not None:yield sample,at


def course(v):
    return math.degrees(math.atan2(v[0],v[2]))%360


class FlightMotion:
    """Infer departure from displacement. These plugins have no wheel-contact bit."""
    def __init__(self):
        self.origin=self.since=self.anchor=None
        self.rest=None
        self.moving_start=False
        self.air=False

    def sample(self,t,p):
        if self.origin is None:
            self.origin=self.anchor=p
            self.since=self.rest=t
            return False
        if dist(p,self.anchor)>.35:
            self.anchor=p
            self.rest=t
        elif t-self.rest>.8:
            self.origin=p
            self.air=False
            self.moving_start=False
        if t-self.since<.65 and dist(p,self.origin)>.35:
            self.moving_start=True
        # A parked start needs a change in height, to avoid taking control
        # on the runway. A flight already in progress can be perfectly flat.
        moving=math.hypot(p[0]-self.origin[0],p[2]-self.origin[2])>1.
        if moving and (abs(p[1]-self.origin[1])>2.5 or
                       (self.moving_start and t-self.since>=1.5)):
            self.air=True
        return self.air


class Track:
    def __init__(self):
        self.path=deque()
        self.raw=None
        self.last=None
        self.distance=0.
        self.adjust=0.
        self.still=0.
        self.ready_since=None
        self.reason='Waiting for leader flight'
        self.motion=FlightMotion()

    def repeated(self,m):
        # Some network updates repeat a remote position while the local
        # clock advances. Measure the next change from the last moving row.
        return (m.leader_id is not None and self.raw is not None and
                m.frame.game>self.raw[0] and math.hypot(*m.velocity)>35 and
                dist(m.other,self.raw[1])<.01)

    def push(self,m,following=False,*,max_step=.20):
        p,v=m.other,m.velocity
        t=m.frame.game
        spd=math.hypot(v[0],v[2])
        q=p
        if self.raw is not None:
            t0,p0,v0=self.raw
            dt=t-t0
            if not 0<dt<=max_step:raise ValueError('Remote clock gap')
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
        obs=Observation(t,q[0],q[2],q[1]+m.frame.altitude-m.frame.y,course(v),spd,v[1])
        airborne=self.motion.sample(t,p)
        if self.path:
            prev=self.path[-1][1]
            ds=math.hypot(obs.x-prev.x,obs.z-prev.z)
            self.distance+=ds
            if ds==0:self.path.pop()
        self.path.append((self.distance,obs))
        while len(self.path)>2 and t-self.path[0][1].t>14:self.path.popleft()
        self.last=obs
        self.reason='' if airborne else 'Waiting for leader departure'
        if self.reason:self.ready_since=None
        elif self.ready_since is None:self.ready_since=t

    @property
    def ready(self):
        return self.ready_since is not None and self.last.t-self.ready_since>=.35


DIRECT=('127.0.0.1',5571)
DIRECT_WHY=dict(WHY, MISSING='No Windows marker', CONFLICT='Multiple Windows markers',
                CONTROLS='Windows controls unavailable')

def direct(raw):
    parts=raw.split(b'|')
    if len(parts)==5 and parts[0]==b'WAITD':
        if parts[1]==b'PAUSE':raise GamePaused('Game paused')
        raise ValueError(DIRECT_WHY.get(parts[1].decode('ascii'),'Waiting for Direct'))
    if len(parts)!=33 or parts[0]!=b'WMD':
        raise ValueError('Unexpected Wingman Direct packet')
    r=decode(b'|'.join([b'WM9',*parts[1:24]]))
    if not r['a_id'] or not r['b_id'] or r['source']!='network':
        raise ValueError('Invalid Direct identities')
    marked=[k for k in TAGS if r[k+'_flag'] in ('hint','local')]
    if len(marked)!=1 or r[marked[0]+'_id']!=int(parts[24]):
        raise ValueError('ID CONFLICT. Need exactly one matching Windows marker.')
    tag=marked[0]
    start=10 if tag=='a' else 18
    frame=Frame.parse(b'|'.join([b'WM3',*parts[1:3],*parts[start:start+6],*parts[25:]]))
    return match(r,frame)
