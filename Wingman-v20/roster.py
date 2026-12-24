"""Read-only WingmanRoster feed. Selection is scoped to one Windows game."""
import base64,math,re,time
from track import Sync,GamePaused,decode,match,number

ROSTER=('127.0.0.1',5571)

class LeaderLost(ValueError):
    pass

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

    def parse(self,data):
        parts=data.decode('ascii').split('|')
        if parts[0]=='WAITR' and len(parts)==5:
            if parts[1]=='PAUSE':raise GamePaused('Game paused')
            raise ValueError('Roster updating | '+parts[1]+' | network '+parts[2]+' | linked '+parts[3])
        if len(parts)<6 or parts[0]!='WMR1' or not re.fullmatch('[0-9a-f]{32}',parts[1]):
            raise ValueError('Invalid WingmanRoster header')
        n=int(parts[5])
        if not 0<=n<=128 or len(parts)!=6+9*n:raise ValueError('Invalid aircraft count')
        objects={}
        for i in range(6,len(parts),9):
            fields=parts[i:i+9]
            k=int(fields[0])
            if k<=0 or k in objects or fields[1] not in ('local','hint','unknown'):
                raise ValueError('Conflicting aircraft identifiers')
            name=base64.b64decode(fields[8],validate=True).decode('utf8')
            name=''.join(c for c in name if c.isprintable()).strip()[:48]
            pos=tuple(map(number,fields[2:5]))
            vel=tuple(map(number,fields[5:8]))
            objects[k]=(fields[:8],name,pos,vel)
        return dict(epoch=parts[1],seq=int(parts[2]),game_s=number(parts[3]),unity=number(parts[4]),planes=objects)

    def snapshot(self,now=None):
        if now is None:now=time.monotonic()
        fresh=self.seen is not None and 0<=now-self.seen<.45
        return dict(epoch=self.epoch,selected=self.selected,local=self.local,
                    rows=self.rows if fresh else [],ready=fresh and self.local is not None,
                    message=self.message if fresh or self.seen is None else 'Waiting for fresh aircraft data')

    def choose(self,epoch,k,now):
        view=self.snapshot(now)
        if (self.selected is not None or not view['ready'] or self.epoch!=epoch or
            k==self.local or not any(row['id']==k for row in self.rows)):
            return False
        self.selected=k
        self.message='Following #'+str(k)
        return True

    def clear(self):
        self.selected=self.local=self.seen=None
        self.rows=[]
        self.pairs.clear()
        self.probes.clear()
        self.sender=None
        self.last_seq=-1
        self.message='Waiting for live list. Choose the leader again.'

    def combine(self,r,frame,at):
        planes=r['planes']
        if self.selected is not None and (r['epoch']!=self.epoch or self.selected not in planes or self.local not in planes):
            raise LeaderLost('Leader or Windows aircraft left the flight')
        if r['epoch']==self.epoch and r['seq']<=self.last_seq:return None
        self.epoch,self.last_seq=r['epoch'],r['seq']
        dt=r['game_s']-frame.game
        if abs(dt)>.06:raise ValueError('Probe and Pair timestamps differ by over 60 ms')
        pred=(frame.x+frame.vx*dt,frame.y+frame.vy*dt,frame.z+frame.vz*dt)
        errors={k:math.dist(v[2],pred) for k,v in planes.items()}
        candidates=[k for k,d in errors.items() if d<=2.5 and
                    math.dist(planes[k][3],(frame.vx,frame.vy,frame.vz))<=6.]
        marked=[k for k,v in planes.items() if v[0][1]=='local']
        mine=candidates[0] if len(candidates)==1 and (not marked or marked==candidates) else None
        if self.selected is not None and mine!=self.local:
            raise LeaderLost('Windows identity changed or became ambiguous')
        self.local=mine
        self.rows=[dict(id=k,name=v[1],speed=round(math.hypot(*v[3])*3.6,1),
                        alt=round(v[2][1]),gap=round(errors[k],1))
                   for k,v in sorted(planes.items())]
        self.seen=at
        if mine is None:
            self.message='Waiting for a unique match to the Windows plane'
            return None
        if self.selected is None:
            self.message=('Choose a leader. Move the Mac plane to identify it by speed.' if len(planes)>1
                          else 'Waiting for another network aircraft')
            return None
        # Reuse the verified pair matching and motion pipeline, keeping
        # bystanders out of the selected identity and formation geometry.
        ids=sorted((mine,self.selected))
        fields=['WM9',str(r['seq']),str(r['game_s']),str(r['unity']),'network','2','2','2']
        for k in ids:fields.extend(planes[k][0])
        m=match(decode('|'.join(fields).encode('ascii')),frame)
        if ids[0 if m.key[-1]=='a' else 1]!=mine:raise LeaderLost('Windows match changed')
        m.leader_id=self.selected
        # Existing activation and stop checks cover every tracked aircraft.
        m.separation=min(math.dist(planes[mine][2],v[2]) for k,v in planes.items() if k!=mine)
        self.message='Leader locked to #'+str(self.selected)
        return m
