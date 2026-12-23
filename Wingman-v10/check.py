"""Exercise the Windows controller with fake keys and simulated SP2 streams only."""
from dataclasses import replace
from pathlib import Path
import tempfile,math,csv
from hold import Frame,wrap
from track import match,decode,Sync,DEST
from pilot import Session,profile,F9
class Fake:
    def __init__(self):
        self.held=None
        self.focus=True
        self.halt=False
        self.manual=False
        self.history=[]
    def down(self,key):return self.halt and key==F9
    def select_game(self):return self.focus
    def focused(self):return self.focus
    def override(self):return self.manual
    def press(self,key):
        assert self.focus and not self.held
        self.history.append(key)
        self.held=key
    def release(self):self.held=None

base=Frame(1,1.,0,3100.,0,0,0,125.,3100.,0.,0.,179.,.4,0.,0.,0.)
def packet(s):
    return ('WM3|'+'|'.join(str(x) for x in vars(s).values())).encode()

def pair(s,remote,local='b',marker='hint'):
    own=(s.x,s.y,s.z,s.vx,s.vy,s.vz)
    parts=['WM9',s.seq,s.game,s.game,'network',2,2,2]
    for slot,i in [('a',-8),('b',-3)]:
        parts.extend([i,marker if local==slot else 'unknown',*(own if slot==local else remote)])
    return '|'.join(map(str,parts)).encode()

def start(s,remote,live=True,local='b'):
    a=Session(Fake(),profile()[0],live)
    for n in range(20):
        t=(n-19)*.04
        f=replace(s,seq=n+1,game=1.665+t,x=s.x+s.vx*t,z=s.z+s.vz*t)
        lead=tuple(remote[i]+remote[i+3]*t for i in range(3))+remote[3:]
        a.packet(match(decode(pair(f,lead,local)),f),t,t)
    assert a.arm(0),a.status
    return a

def tests():
    s=replace(base,heading=0.)
    remote=(0.,3100.,200.,0.,0.,125.)
    for slot in 'ab':
        stream=Sync()
        assert not list(stream.feed(True,pair(s,remote,slot),DEST,1.))
        m,t=next(stream.feed(False,packet(s),('127.0.0.1',1234),1.01))
        assert m.key[-1]==slot and t==1.
        assert match(decode(pair(s,remote,slot)),replace(s,game=1.03,z=3.75)).error<.001
    for delta in [dict(game=1.08),dict(x=5),dict(vz=0)]:
        try:match(decode(pair(s,remote)),replace(s,**delta))
        except ValueError:pass
        else:raise AssertionError('invalid input passed')
    for scenario in ('focus','timeout','override','F9','change','jump','close','expired'):
        a=start(s,remote)
        a.kb.held='KeyD'
        if scenario=='focus':a.kb.focus=False
        if scenario=='override':a.kb.manual=True
        if scenario=='F9':a.kb.halt=True
        if scenario=='expired':a.at=-241
        if scenario in ('jump','change','close'):
            f=replace(s,game=1.705,seq=21,z=5)
            m=match(decode(pair(f,(0.,3100.,205.,0.,0.,125.),'a' if scenario=='change' else 'b')),f)
            if scenario=='jump':m.other=(0.,3100.,4000.)
            if scenario=='close':m.separation=35.
            a.packet(m,.04,.04)
        a.tick(.21 if scenario=='timeout' else .05)
        assert a.stop and a.kb.held is None,scenario
    parked=(0.,1.,10.,0.,0.,0.)
    a=start(s,parked)
    for n in range(1,101):
        f=replace(s,game=1.665+.04*n,seq=20+n,z=5*n)
        a.tick(.04*n)
        a.packet(match(decode(pair(f,parked)),f),.04*n,.04*n)
    assert not a.stop and not a.route and not a.kb.history
    print('Passed both track orders, timestamp, identity, hold, jump, proximity, focus, F9 and timeout checks.')

def simulate(live=True,side=22.,height=6.,lead=200.,speed=100.,turnrate=.45):
    bank=0.
    pitch=.42
    head=slip=0.
    initial=trim=.65
    throttle_rate=.22
    power_gain=3.4
    disturb=False
    leader_x=side
    leader_z=lead
    angle=0.
    remote=(leader_x,3100.+height,leader_z,0.,0.,speed)
    # Toy SP2-style response using one flight's approximate rate fits.
    cruise=speed
    def velocity(h,g):
        h,g=map(math.radians,(h+slip,g))
        return speed*math.cos(g)*math.sin(h),speed*math.sin(g),speed*math.cos(g)*math.cos(h)
    vx,vy,vz=velocity(head,pitch-.42)
    s=replace(base,bank=bank,pitch=pitch,throttle=initial,heading=head,vy=vy,vx=vx,vz=vz)
    a=start(s,remote,live)
    q=p=u=v=0.
    gamma=pitch-.42
    power=initial
    alt=s.altitude
    x=z=0.
    n=20
    ds=.005
    for j in range(1,18002):
        t=j*ds
        a.tick(t)
        if a.stop:break
        codes=a.b.axes([a.kb.held])
        def approach(x,goal,step):return x+max(-step,min(step,goal-x))
        u=approach(u,codes['roll'],ds*5)
        v=approach(v,codes['pitch'],ds*5)
        power=max(0,min(1,power+ds*throttle_rate*codes['throttle']))
        p+=(163*u-p)*ds/.1855
        q+=(21.79*v-q)*ds/.126
        bank-=p*ds
        pitch+=q*ds
        gamma+=ds*(pitch-.42-gamma)/.78
        head-=ds*math.degrees(9.81*math.tan(math.radians(bank))/speed)
        speed+=ds*(power_gain*(power-trim)-.045*(speed-cruise)-9.81*math.sin(math.radians(gamma)))
        if disturb and j==1800:bank-=6;pitch-=2;speed-=4
        vx,vy,vz=velocity(head,gamma)
        alt+=ds*vy;x+=ds*vx;z+=ds*vz
        if 12<t<35:angle+=math.radians(turnrate)*ds
        ux,uz=cruise*math.sin(angle),cruise*math.cos(angle)
        leader_x+=ds*ux
        leader_z+=ds*uz
        if j%8==0:
            n+=1
            sample=Frame(n,1.665+t,x,alt,z,vx,vy,vz,alt,pitch,bank,wrap(head),power,-v,u,0.)
            remote=(leader_x,3100.+height,leader_z,ux,0.,uz)
            a.packet(match(decode(pair(sample,remote)),sample),t,t)
    assert a.kb.held is None

    assert a.route and a.stop=='60-second follow complete', (a.status,a.stop)
    assert live or not a.kb.history
    print(a.stop, 'simulated taps',len(a.kb.history), 'final slot error %.2f m'%a.route.history[-1].slot_error_m)
    return a

if __name__=='__main__':
    tests()
    preview=simulate(False,turnrate=0.)
    a=simulate()
    assert a.taps>0 and a.successes>0
    assert a.route.history[-1].slot_error_m<35
    with tempfile.TemporaryDirectory() as td:
        dest=Path(td)
        a.save(dest)
        assert len(list(dest.glob('*.html')))==1
        file=next(p for p in dest.glob('*.csv') if 'hold' not in p.name)
        with file.open() as f:
            rows=list(csv.reader(f))
            assert len(rows)==len(a.rows)+1 and all(len(row)==len(rows[0]) for row in rows)
    print('Offline tests passed. No Windows inputs sent. No game connection.')
