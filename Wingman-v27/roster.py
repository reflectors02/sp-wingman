"""Per-aircraft telemetry for the Windows SimplePlanes 2 multiplayer client."""
import base64,math,re,time
from track import Sync,GamePaused,decode,match,number

ROSTER=('127.0.0.1',5571)

class LeaderLost(ValueError):
    """The old match cannot be trusted in this flight."""

class MissingLeader(LeaderLost):
    """The same Windows plane is verified but its chosen leader is unavailable."""

class MissingLocal(ValueError):
    """A roster arrived without a verifiable local row."""

class RosterSync(Sync):
    destination=ROSTER
    def __init__(self):
        super().__init__()
        self.epoch=''
        self.local=self.selected=None
        self.rows=[]
        self.seen=None
        self.message='Waiting for WingmanRoster on Windows. Run SETUP_ROSTER.cmd once.'
        self.last_seq=-1
        self.version=0
        self.skipped=self.partial=0
        self.nearest=math.inf

    def request(self,sock):
        # The new plugin uses the extended format for the rest of this lease.
        # Old plugins ignore WMR2 and answer the original request instead.
        sock.sendto(b'WMR2-READ',ROSTER)
        if self.version!=2:sock.sendto(b'WMR1-READ',ROSTER)

    def parse(self,data):
        parts=data.decode('ascii').split('|')
        if parts[0]=='WAITR' and len(parts)==5:
            if parts[1]=='PAUSE':raise GamePaused('Game paused')
            raise ValueError('Roster updating | '+parts[1]+' | network '+parts[2]+' | linked '+parts[3])
        if len(parts)<6 or parts[0] not in ('WMR1','WMR2') or not re.fullmatch('[0-9a-f]{32}',parts[1]):
            raise ValueError('Invalid WingmanRoster header')
        version=int(parts[0][-1])
        start=7 if version==2 else 6
        n=int(parts[5])
        if not 0<=n<=128 or len(parts)!=start+9*n:raise ValueError('Invalid aircraft count')
        skipped=int(parts[6]) if version==2 else 0
        seq,game,unity=int(parts[2]),number(parts[3]),number(parts[4])
        if min(seq,game,unity,skipped)<0:raise ValueError('Invalid roster clock or counts')
        objects={}
        ids=set()
        for i in range(start,len(parts),9):
            fields=parts[i:i+9]
            k=int(fields[0])
            if k<=0 or k in ids or fields[1] not in ('local','hint','unknown'):
                raise ValueError('Conflicting aircraft identifiers')
            ids.add(k)
            # Display text and velocity are optional for proximity. Never
            # silently reinterpret bad coordinates or infer an aircraft ID.
            try:name=base64.b64decode(fields[8],validate=True).decode('utf8')
            except ValueError:name=''
            name=''.join(c for c in name if c.isprintable()).strip()[:48]
            try:pos=tuple(map(number,fields[2:5]))
            except ValueError:
                if fields[1]=='local':raise MissingLocal('Windows position unavailable')
                skipped+=1
                continue
            try:vel=tuple(map(number,fields[5:8]))
            except ValueError:vel=None
            objects[k]=(fields[:8],name,pos,vel)
        return dict(epoch=parts[1],seq=seq,game_s=game,unity=unity,planes=objects,
                    skipped=skipped,version=version)

    def snapshot(self,now=None):
        if now is None:now=time.monotonic()
        fresh=self.seen is not None and 0<=now-self.seen<.45
        return dict(epoch=self.epoch,selected=self.selected,local=self.local,
                    rows=self.rows if fresh else [],ready=fresh and self.local is not None,
                    version=self.version,skipped=self.skipped if fresh else 0,
                    partial=self.partial if fresh else 0,
                    message=self.message if fresh or self.seen is None else 'Waiting for fresh aircraft data')

    def choose(self,epoch,k,now):
        view=self.snapshot(now)
        if (self.selected is not None or not view['ready'] or self.epoch!=epoch or
            k==self.local or not any(row['id']==k and row['speed'] is not None for row in self.rows)):
            return False
        self.selected=k
        self.message='Following #'+str(k)
        return True

    def verifies(self,m):
        # A click identifies only the leader. Accept the Windows aircraft
        # only from the current, uniquely Probe-matched roster report.
        if (self.seen is None or not self.epoch or m.roster_epoch!=self.epoch or
                self.local is None or self.selected is None or self.selected==self.local or
                m.leader_id!=self.selected or m.frame.seq!=self.last_seq):
            return False
        mine=0 if m.key[-1]=='a' else 1
        return (m.key[mine]==self.local and m.key[1-mine]==self.selected and
                m.key[3-mine]!='local')

    def clear(self):
        self.selected=self.local=self.seen=None
        self.rows=[]
        self.pairs.clear()
        self.probes.clear()
        self.sender=None
        self.last_seq=-1
        self.nearest=math.inf
        self.skipped=self.partial=0
        self.message='Waiting for live list. Choose the leader again.'

    def combine(self,r,frame,at):
        planes=r['planes']
        if self.selected is not None and r['epoch']!=self.epoch:
            raise LeaderLost('Windows identity changed with the game session')
        if r['epoch']==self.epoch and r['seq']<=self.last_seq:return None
        dt=r['game_s']-frame.game
        if abs(dt)>.06:raise ValueError('Probe and Pair timestamps differ by over 60 ms')
        self.epoch,self.last_seq=r['epoch'],r['seq']
        self.version,self.skipped=r['version'],r['skipped']
        self.partial=sum(v[3] is None for v in planes.values())
        pred=(frame.x+frame.vx*dt,frame.y+frame.vy*dt,frame.z+frame.vz*dt)
        errors={k:math.dist(v[2],pred) for k,v in planes.items()}
        candidates=[k for k,d in errors.items() if d<=2.5 and planes[k][3] is not None and
                    math.dist(planes[k][3],(frame.vx,frame.vy,frame.vz))<=6.]
        marked=[k for k,v in planes.items() if v[0][1]=='local']
        mine=candidates[0] if len(candidates)==1 and (not marked or marked==candidates) else None
        if self.selected is not None and mine!=self.local:
            if len(candidates)>1 and self.local in candidates and (not marked or marked==[self.local]):
                # A near-identical crossing can make the Probe ambiguous.
                # Keep the requested ID and wait for a unique reading.
                self.seen=None
                raise MissingLocal(f'Leader #{self.selected} kept | Waiting for a unique Windows match')
            if not candidates and (not marked or marked==[self.local]) and (
                    self.local not in planes or planes[self.local][3] is None):
                self.seen=None
                raise MissingLocal('Windows roster row unavailable')
            raise LeaderLost('Windows identity changed or became ambiguous')
        self.local=mine
        origin=planes[mine][2] if mine is not None else pred
        self.nearest=min((math.dist(origin,v[2]) for k,v in planes.items() if k!=mine),default=math.inf)
        self.rows=[dict(id=k,name=v[1],speed=round(math.hypot(*v[3])*3.6,1) if v[3] is not None else None,
                        alt=round(v[2][1]),gap=round(math.dist(origin,v[2]),1))
                   for k,v in sorted(planes.items())]
        self.seen=at
        if mine is None:
            self.message='Waiting for a unique match to the Windows plane'
            return None
        if self.selected is None:
            self.message=('Choose a leader. Move the Mac plane to identify it by speed.' if len(planes)>1
                          else 'Waiting for another network aircraft')
            return None
        if self.selected not in planes or planes[self.selected][3] is None:
            self.message='Waiting for flight data from #'+str(self.selected)
            raise MissingLeader(self.message)
        ids=sorted((mine,self.selected))
        fields=['WM9',str(r['seq']),str(r['game_s']),str(r['unity']),'network','2','2','2']
        for k in ids:fields.extend(planes[k][0])
        m=match(decode('|'.join(fields).encode('ascii')),frame)
        if ids[0 if m.key[-1]=='a' else 1]!=mine:raise LeaderLost('Windows identity changed')
        m.leader_id=self.selected
        m.roster_epoch=self.epoch
        m.separation=self.nearest
        self.message=f'Windows #{mine} matched by Probe | Leader #{self.selected} locked'
        return m
