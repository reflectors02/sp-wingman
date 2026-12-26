"""Single-frame SP2 roster. No dependency on the solo Probe's cached object."""
import math
from hold import Frame
from ownership import LocalMotionProof
from roster import RosterSync, ROSTER, MissingLocal, MissingLeader, LeaderLost


class FlightRoster(RosterSync):
    unified=True

    def __init__(self,kb):
        super().__init__()
        self.kb=kb
        self.proof=LocalMotionProof()
        self.owner=None
        self.method=''
        self.unavailable=None
        self.message='Waiting for Roster 2.4. Close the game and run SETUP_ROSTER.cmd to upgrade.'

    def clear(self):
        super().clear()
        self.forget_owner()
        self.version=0
        self.epoch=''

    def clear_leader(self):
        self.selected=self.seen=None
        self.probes.clear()
        self.pairs.clear()
        self.proof.reset()
        self.message='Choose the Mac aircraft to follow.'

    def forget_owner(self):
        self.proof.reset()
        self.owner=self.local=self.unavailable=None
        self.method=''

    def request(self,sock):
        # Once the owner is known only that aircraft needs control fields.
        suffix=f'|{self.epoch}|{self.owner}' if self.owner and self.epoch else ''
        sock.sendto(('WMR3-READ'+suffix).encode('ascii'),ROSTER)
        if not self.version:
            # Discovery only. An old DLL cannot enable this controller.
            sock.sendto(b'WMR2-READ',ROSTER)
            sock.sendto(b'WMR1-READ',ROSTER)

    def unpack(self,data):
        if data.startswith(b'WAITR|'):
            return super().parse(data) # raises GamePaused or a status message
        if data.startswith((b'WMR1|',b'WMR2|')):
            raise MissingLocal('Older roster. Close the Windows game and run SETUP_ROSTER.cmd for 2.4.')
        parts=data.split(b'|')
        if len(parts)<7 or parts[0]!=b'WMR3' or not 0<=int(parts[5])<=128 or len(parts)!=7+17*int(parts[5]):
            raise MissingLocal('Incomplete Roster 2.4 report')
        common=[b'WMR2',*parts[1:7]]
        rows=[parts[i:i+17] for i in range(7,len(parts),17)]
        for row in rows:common.extend(row[:9])
        report=super().parse(b'|'.join(common))
        report['version']=3
        frames={}
        for row in rows:
            if not all(row[9:]):continue
            try:
                # Same validated fields and signs as WM3, captured from the
                # exact object the roster used for position and velocity.
                frame=Frame.parse(b'|'.join((b'WM3',parts[2],parts[3],*row[2:8],*row[9:])))
            except (ValueError,OverflowError):continue
            frames[int(row[0])]=frame
        return report,frames

    def snapshot(self,now=None):
        view=super().snapshot(now)
        view.update(unified=True,method=self.method,owner=self.owner)
        if self.owner is None:
            view['ready']=self.version==3 and bool(view['rows'])
        return view

    def set_owner(self,epoch,k,now):
        # A UI choice still requires a current valid local frame. A confirmed
        # game owner cannot be overridden. A fresh report must follow a click.
        view=self.snapshot(now)
        if (self.owner is not None or epoch!=self.epoch or k==self.selected or
                not any(row['id']==k and row.get('usable') for row in view['rows'])):
            return False
        self.owner=k
        self.method='chosen in panel'
        self.seen=None
        self.proof.reset()
        self.message=f'Checking Windows #{k}'
        return True

    def waiting_rows(self,r,frames,at):
        self.epoch,self.last_seq,self.version=r['epoch'],r['seq'],3
        self.skipped=r['skipped']
        self.partial=sum(v[3] is None for v in r['planes'].values())
        self.rows=[]
        for k,v in sorted(r['planes'].items()):
            f=frames.get(k)
            self.rows.append(dict(id=k,name=v[1],speed=round(math.hypot(*v[3])*3.6,1)
                                  if v[3] is not None else None,alt=round(v[2][1]),gap=None,
                                  heading=round(f.heading)%360 if f else None,usable=f is not None))
        self.seen=at
        self.message=self.proof.message+' | Or select This is Windows using your gauges.'

    def feed(self,is_pair,data,src,now):
        if not is_pair or src!=ROSTER:return
        try:r,frames=self.unpack(data)
        except ValueError:
            self.seen=None
            self.proof.reset()
            raise
        if self.epoch and self.epoch!=r['epoch']:
            if self.selected is not None or self.owner is not None:
                raise LeaderLost('Windows game session changed')
            self.clear()
        if r['epoch']==self.epoch and r['seq']<=self.last_seq:return
        marked=[k for k,v in r['planes'].items() if v[0][1]=='local']
        if len(marked)>1:
            self.seen=None
            self.proof.reset()
            raise MissingLocal('Multiple explicit Windows owners. Waiting for a unique game marker.')
        if marked:
            if self.owner and marked[0]!=self.owner:
                raise LeaderLost('Windows player marker changed')
            self.owner=marked[0]
            self.method='game marker'
            self.proof.reset()
        if self.owner is None:
            self.owner=self.proof.sample(now,r['game_s'],frames,self.kb)
            if self.owner is None:
                self.waiting_rows(r,frames,now)
                return
            self.method='flight keys'
            self.proof.reset()
        if self.owner==self.selected:
            raise LeaderLost('The chosen leader is the Windows aircraft')
        s=frames.get(self.owner)
        if s is None:
            self.seen=None
            if self.unavailable is None:self.unavailable=now
            if now-self.unavailable>4. and self.owner not in r['planes']:
                raise LeaderLost('Windows aircraft left the roster')
            raise MissingLocal(f'Waiting for Windows #{self.owner} flight data')
        self.unavailable=None
        self.local=self.owner
        # Preserve full-roster ambiguity and session checks. Only publish
        # local hold telemetry when this report passed those checks.
        try:
            m=super().combine(r,s,now)
        except MissingLeader:
            self.probes.append((s,now))
            raise
        if self.local!=self.owner:
            self.seen=None
            raise MissingLocal('Waiting for distinct Windows aircraft motion')
        self.probes.append((s,now))
        for row in self.rows:
            if row['id']==self.owner:
                row.update(heading=round(s.heading)%360,throttle=round(100*s.throttle))
        lock=f'Windows #{self.owner} ({self.method})'
        self.message=lock+(f' | Leader #{self.selected} locked' if self.selected else ' | Choose the Mac to follow')
        if m is not None:yield m,now
