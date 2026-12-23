"""Offline game-controller tests with fake input only. No Windows access."""
import csv,math,sys
from leader import Scenario,VirtualLeader
from follower import Follower,Observation
from dataclasses import replace
from pathlib import Path
from hold import Frame,Hold,wrap,continuous,readiness,HELLCAT,ORIGINAL,read_speed,FlightProfile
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
TEST=FlightProfile("Test",250,750,200,800)
def start(s=base,live=True,turn=0,target=None):
    kb=Fake()
    session=Session(kb,profile()[0],live,TEST,turn,target)
    for n in range(20):
        session.packet(packet(replace(s,seq=n+1,game=1.+n*.035)),1,n*.035-.665)
    assert session.arm(0)
    return session

def ranges():
    from tempfile import TemporaryDirectory
    # Exercise the shipping preset independently of local speed.json edits.
    with TemporaryDirectory() as d:
        path=Path(d)/'speed.json'
        path.write_text('{"minimum_kmh":250,"maximum_kmh":750,"extra_margin_after_F8_kmh":50}')
        flight=read_speed(path)
        path.write_text('{"minimum_kmh":200,"maximum_kmh":900,"extra_margin_after_F8_kmh":75}')
        wide=read_speed(path)
        assert (wide.arm_low,wide.arm_high,wide.stop_low,wide.stop_high)==(200,900,125,975)
        path.write_text('{"minimum_kmh":950,"maximum_kmh":900,"extra_margin_after_F8_kmh":75}')
        try:read_speed(path)
        except ValueError:pass
        else:raise AssertionError('inverted speed limits accepted')
    for kph in (249.9,250,355.4,400,450,484.4,500,574,610,750,750.1,1044):
        frame=replace(base,vz=kph/3.6)
        for live in [True,False]:
            session=Session(Fake(),profile()[0],live,flight)
            for idx in range(24):
                session.packet(packet(replace(frame,seq=idx+1,game=1.+idx*.035)),1,idx*.035)
            valid=250<=kph<=750
            assert session.arm(23*.035)==valid,kph
            if valid:
                assert abs(session.hold.spd*3.6-kph)<1e-6
                for j in range(24,90):
                    session.packet(packet(replace(frame,seq=j+1,game=1.+j*.035)),1,j*.035)
                assert not session.stop and not session.kb.history
        assert (not readiness(frame,ORIGINAL))==(810<=kph<=1314)
    for kph in (199.9,200,300,650,800,800.1):
        assert bool(Hold(base,flight).limits(replace(base,vz=kph/3.6)))==(kph<200 or kph>800)
    for altitude in (-25.,0.,1.,1626.,8000.):
        for vy in (-85.,85.):
            s=replace(base,altitude=altitude,y=altitude,vy=vy,vz=95.)
            assert not readiness(s,flight) and not Hold(base,flight).limits(s)
    for offset in (-500,500):
        s=replace(base,y=base.y+offset,altitude=base.altitude+offset)
        hold=Hold(base,flight)
        assert not hold.limits(s)
        tap=hold.update(s,.3)
        assert tap.axis=='pitch' and tap.direction*offset<0
    # Keep sending continuous game packets well beyond the previous drift limit.
    for vy in (-85.,85.):
        frame=replace(base,vy=vy,vz=95.)
        session=start(frame,live=False)
        for n in range(1,201):
            t=n*.035
            y=frame.y+t*vy
            session.tick(t)
            session.packet(packet(replace(frame,seq=n+20,game=1.665+t,y=y,
                                          altitude=y,z=t*frame.vz)),1,t)
        assert not session.stop and len(session.rows)==200 and not any(session.preview_limits)
        assert abs(session.rows[-1][-5])>590 and not session.kb.history
        assert any(row[-2] for row in session.rows[-30:])
    assert 'Heading' in Hold(base,flight).limits(replace(base,heading=150))
    print('PASS: editable range, 250-750 engagement, 200-800 after capture, no altitude or vertical-speed cutoff')

def activation():
    from tempfile import TemporaryDirectory
    from pilot import MIN_FRAMES
    for live in (False,True):
        k=Fake()
        a=Session(k,profile()[0],live,TEST)
        for n in range(1,51):
            # Corrections every fourth frame used to prevent F8 indefinitely.
            s=replace(base,seq=n,game=1+n*.035,roll_input=.14 if n%4==0 else 0.)
            a.packet(packet(s),1,n*.035)
            if n==5:assert not a.arm(n*.035) and '5/12' in a.status
            if n==48:
                assert a.stable==MIN_FRAMES and not a.arm(n*.035) and 'roll +0.140' in a.status
        assert not a.hold and not k.history
        assert a.arm(50*.035) and not k.history
    a=Session(Fake(),profile()[0],False,TEST)
    for n in range(1,20):
        a.packet(packet(replace(base,seq=n,game=n*.035)),1,n*.035)
    assert not a.arm(.79) and 'ms old' in a.status
    a.packet(packet(replace(base,seq=32,game=.7)),1,.7)
    assert not a.arm(.7) and 'sequence' in a.status
    a.packet(packet(replace(base,seq=33,game=.735)),2,.735)
    assert not a.arm(.735) and 'sender' in a.status
    a.tick(1.0)
    assert not a.arm(1.) and 'No telemetry' in a.status
    a.finish('F9 stop')
    with TemporaryDirectory() as tmp:
        a.save(Path(tmp))
        text=next(Path(tmp).glob('activation-*.txt')).read_text(encoding='utf8')
        assert 'sequence' in text and 'sender' in text and 'F9 stop' in text
    for opt,why in [({'pitch':8.1},'pitch'),({'bank':11},'bank'),
                    ({'pitch_input':-.08},'pitch'),({'yaw_input':.3},'yaw'),({'vz':240},'Slow to')]:
        assert why in readiness(replace(base,**opt),TEST)
    print('PASS: intermittent control corrections, freshness, no queued F8 and refusal log')

def manual_preview():
    from windows_keys import VK
    a=start(live=False)
    a.kb.manual=True
    for n in range(1,2573):
        t=n*.035
        a.tick(t)
        if a.stop:break
        code=[*VK.values(),81,69][n%8]
        a.kb.down=lambda key:key==code
        s=replace(base,seq=20+n,game=1.665+t,bank=40. if 10<t<12 else 5.,pitch_input=-.325)
        a.packet(packet(s),1,t)
    a.tick(90.01)
    assert a.stop.startswith('90-second') and not a.kb.history and len(a.rows)>2500
    assert any(a.preview_limits) and all(not row[-2] for row,why in zip(a.rows,a.preview_limits) if why)
    assert any(row[-2] for row in a.rows if row[0]>12)
    for key in (F9,27):
        b=start(live=False)
        b.kb.down=lambda k:k==key
        b.tick(.01)
        assert b.stop and not b.kb.history
    for live in (False,True):
        b=start(live=live)
        b.kb.manual=True
        b.tick(.01)
        assert bool(b.stop)==live
    print('PASS: preview accepts manual controls for 90 s, no keys sent, live takeover preserved')

def guards():
    assert wrap(-358)==2 and wrap(358)==-2
    for change in ('timeout','focus','stop','manual','pause','bad','reset','inverted','skip','jump'):
        a=start(replace(base,bank=7.))
        a.packet(packet(replace(base,bank=7.,seq=21,game=1.765)),1,.10)
        a.packet(packet(replace(base,bank=7.,seq=22,game=1.83)),1,.165)
        assert a.kb.held=='KeyD'
        if change=='focus':a.kb.focus=False
        if change=='stop':a.kb.halt=True
        if change=='manual':a.kb.manual=True
        if change=='pause':a.packet(b'WM3:PAUSE',1,.18)
        if change=='bad':a.packet(b'invalid',1,.18)
        if change=='reset':a.packet(packet(base),1,.18)
        if change=='inverted':a.packet(packet(replace(base,seq=23,game=1.85,roll_input=-.55)),1,.18)
        if change=='jump':a.packet(packet(replace(base,seq=23,game=1.85,x=3000)),1,.18)
        if change=='skip':a.packet(packet(replace(base,seq=50,game=1.85)),1,.18)
        a.tick(.38 if change=='timeout' else .19)
        assert a.stop and a.kb.held is None,change
    a=start(replace(base,bank=-6.),False)
    for j in range(1,22):
        a.packet(packet(replace(base,bank=-6.,seq=20+j,game=1.665+j*.035)),1,.035*j)
        a.tick(j*.035)
    assert not a.kb.history and a.taps>0
    a=start(replace(base,bank=-6.))
    for j in range(1,22):
        a.tick(j*.035)
        a.packet(packet(replace(base,bank=-6.,seq=20+j,game=1.665+j*.035)),1,.035*j)
    assert 'No visible roll' in a.stop and a.kb.held is None
    for changes,axis,sign in [({'pitch':5,'vy':20},'pitch',-1),({'pitch':-5,'vy':-20},'pitch',1),
                              ({'bank':5},'roll',1),({'bank':-5},'roll',-1),
                              ({'vz':119},'throttle',1),({'vz':131},'throttle',-1),
                              ({'heading':-179},'roll',-1)]:
        cmd=Hold(base).update(replace(base,**changes),.2)
        assert cmd and (cmd.axis,cmd.direction)==(axis,sign)
    print('PASS: signs, angle wrapping, preview, release and stop checks')

def mock_flight(bank=6.,pitch=3.,disturb=True,live=True,turn=0,target=None,speed=125.,head=179.,slip=0.,throttle_rate=.22,power_gain=3.4,initial=.65,trim=.65):
    # Toy SP2-style response using one flight's approximate rate fits.
    cruise=speed
    def velocity(h,g):
        h,g=map(math.radians,(h+slip,g))
        return speed*math.cos(g)*math.sin(h),speed*math.sin(g),speed*math.cos(g)*math.cos(h)
    vx,vy,vz=velocity(head,pitch-.42)
    s=replace(base,bank=bank,pitch=pitch,throttle=initial,heading=head,vy=vy,vx=vx,vz=vz)
    a=start(s,live,turn,target)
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
        if j%7==0:
            n+=1
            sample=Frame(n,1.665+t,x,alt,z,vx,vy,vz,alt,pitch,bank,wrap(head),power,-v,u,0.)
            a.packet(packet(sample),1,t)
    assert a.kb.held is None
    print(a.stop, 'taps', a.taps, 'final drift (m, deg, m/s)',[round(x,2) for x in a.hold.errors(sample)])
    if target:
        print(next(line for line in a.route.summary() if line.startswith('3D slot')))
        return a
    assert a.stop.startswith('90-second')
    assert not live or (abs(alt-a.hold.alt)<12 and abs(wrap(head-a.hold.hdg))<3 and abs(speed-cruise)<5)
    if turn:
        assert a.kb.history[0]==('KeyD' if turn>0 else 'KeyA')
        assert 'KeyD' in a.kb.history and 'KeyA' in a.kb.history
        assert abs(wrap(head-a.hold.hdg))<1.5 and abs(bank)<3
    return a

def pitch_checks():
    for direction in (1,-1):
        # Very near target and moving away from level at 12 m/s.
        s=replace(base,vy=12*direction,altitude=base.altitude-1.17*direction,
                  y=base.y-1.17*direction,vz=168)
        hold=Hold(s,TEST)
        hold.alt=base.altitude
        tap=hold.update(s,.2)
        assert tap.axis=='pitch' and tap.direction==-direction and tap.seconds<=.1
        assert hold.update(s,.68) is None
        assert hold.update(s,.74).axis=='pitch'
    assert Hold(base,TEST).update(replace(base,vy=1.),.2) is None
    for turn in (8,-8):
        for heading in (179.,-179.,359.,1.):
            s=replace(base,heading=heading)
            hold=Hold(s,TEST,turn)
            assert hold.errors(s)==(0,turn,0) and not hold.limits(s)
            assert hold.update(s,.2).direction==(1 if turn>0 else -1)
            assert hold.update(replace(s,heading=wrap(heading+turn)),.9) is None
    print('PASS: vertical speed, pitch limits, shorter taps and heading wrap')

def causal_test():
    # Same observed history with different future random draws. Both sessions
    # use the actual command selector. Preview keeps all OS keys disabled.
    s=replace(base,heading=0.)
    a=start(s,False,target=Scenario(seed=123))
    b=start(s,False,target=Scenario(seed=123))
    first_difference=None
    commands_changed=False
    for j in range(1,1250):
        t=.035*j
        if j==700:b.virtual.rng.seed(9127)
        p=packet(replace(s,seq=20+j,game=1.665+t,z=125*t))
        for session in (a,b):
            session.tick(t)
            session.packet(p,1,t)
            assert not session.stop and not session.kb.history
        x,y=a.route.history[-1],b.route.history[-1]
        if x[:6]==y[:6] and first_difference is None:
            assert x==y and a.rows[-1]==b.rows[-1]
        else:
            if first_difference is None:first_difference=t
            if a.rows[-1][-2:]!=b.rows[-1][-2:]:commands_changed=True
    assert first_difference and first_difference>29 and commands_changed
    assert any(row[-2] for row in a.rows if row[0]<first_difference)
    print(f'PASS: same observations gave identical commands until routes diverged at {first_difference:.2f} s')

def leader_tests():
    from tempfile import TemporaryDirectory
    import json
    print('Configured scenario:',Scenario.load().describe())
    with TemporaryDirectory() as td:
        p=Path(td)/'leader.json'
        for k,v in [('trail_m',99),('trail_m',501),('trail_m',True),('trail_m',float('nan')),
                    ('seed',-1),('seed',2**32),('seed',.5),('seed',True),('seed','1')]:
            raw={'trail_m':100,'seed':None}
            raw[k]=v
            p.write_text(json.dumps(raw))
            try:Scenario.load(p)
            except ValueError:pass
            else:raise AssertionError(raw)
    s=replace(base,heading=0.,vx=0.,vz=100.)
    obs=Observation(0,0,100,s.altitude,0,100)
    f=Follower(100,s,TEST,obs)
    for i in range(1,121):
        t=i*.04
        nav=f.step(replace(s,game=s.game+t,z=100*t),obs._replace(t=t,z=100*(1+t),altitude=3100+2*t))
        assert abs(nav.slot_altitude_m-(3100+2*max(0,t-1)))<1e-6
        assert abs(nav.slot_z-100*t)<1e-6 and abs(nav.slot_age_s-1)<1e-6
    for invalid in (obs,obs._replace(t=t+.04,x=float('nan')),obs._replace(t=t+1)):
        try:f.step(replace(s,game=s.game+t+.04),invalid)
        except ValueError:pass
        else:raise AssertionError('Accepted invalid leader data')
    for heading in (-179,179,359,1):
        v=math.radians(heading)
        start_s=replace(s,heading=heading,vx=100*math.sin(v),vz=100*math.cos(v))
        one=VirtualLeader(Scenario(seed=5),start_s,TEST)
        two=VirtualLeader(Scenario(seed=5),start_s,TEST)
        for j in range(1,2251):
            lead=one.observe(.04*j)
            if j%50==0:assert lead==two.observe(.04*j)
    causal_test()
    for live in (True,False):
        a=start(replace(s,bank=6),live,target=Scenario(seed=1))
        for j in range(1,6):
            t=.035*j
            a.tick(t)
            a.packet(packet(replace(s,seq=j+20,bank=6,game=1.665+t,z=100*t)),1,t)
        assert a.kb.history==(['KeyD'] if live else [])
        a.kb.halt=True
        a.tick(.18)
        assert a.stop=='F9 stop' and not a.kb.held
    for seed,speed,h,slip in [(0,82,194.47,.48),(1,95,207.68,.95),(2,110.6,207.60,.88),
                              (3,125,358,0),(4,131,233.8,.35),(5,144,178,.18)]:
        a=mock_flight(0,.42,False,target=Scenario(seed=seed),speed=speed,head=h,slip=slip)
        history=a.route.history
        assert a.stop=='90-second test complete' and len(a.rows)==len(history)>2500
        assert {'KeyA','KeyD','Shift','Control','KeyW','KeyS'}<=set(a.kb.history)
        assert max(r.slot_error_m for r in history)<25
        assert max(r.leader_altitude_m for r in history)-min(r.leader_altitude_m for r in history)>11
        assert max(r.leader_kmh for r in history)-min(r.leader_kmh for r in history)>4
        for row,r in zip(a.rows,history):
            assert abs(row[9]+row[-5]-r.slot_altitude_m)<1e-7
            assert abs(r.path_distance_m-r.slot_distance_m-100)<1e-7
            assert r.slot_age_s>0
            assert abs(math.hypot(r.along_error_m,r.lateral_error_m,row[-5])-r.slot_error_m)<1e-6
    disturbed=mock_flight(0,.42,True,target=Scenario(seed=42),speed=105)
    assert disturbed.stop=='90-second test complete'
    assert disturbed.route.history[-1].slot_error_m<35
    miss=mock_flight(0,.42,False,False,target=Scenario(seed=3))
    assert not miss.kb.history and max(n.slot_error_m for n in miss.route.history)>40
    print('PASS: reproducible virtual paths, altitude history, seed validation, 90 s tracking, F9 and preview')

def replay(file):
    with open(file,encoding='utf-8-sig',newline='') as f:
        data=[]
        for r in csv.DictReader(f):
            if 'seq' in r:r.update(sequence=r['seq'],game_s=r['game'])
            data.append((float(r['elapsed_s']),Frame.csv(r)))
    valid=sum(continuous(a[1],b[1]) for a,b in zip(data,data[1:]))
    print('Log samples',len(data),'continuous transitions',valid,'/',len(data)-1)
    a=Session(Fake(),profile()[0],False,target=Scenario.load())
    for i,(t,s) in enumerate(data):
        a.tick(t)
        a.packet(packet(s),1,t)
        if not a.hold and not a.waiting(t):a.arm(t)
        if a.stop: break
    assert not a.kb.history
    if not a.hold:
        print('No valid activation window for this profile.');return a
    print('Read-only replay stopped at %.2f s:'%t,a.stop,'| proposed taps',a.taps)
    return a

if __name__=='__main__':
    ranges()
    activation()
    manual_preview()
    guards()
    for args in [(6,3),(-7,-4),(0,.42,False)]:mock_flight(*args)
    pitch_checks()
    for offset in (8,-8):mock_flight(0,.42,False,turn=offset)
    print('PASS: five synthetic flights including both turns. Windows and in-game behavior still need testing.')
    leader_tests()
    if len(sys.argv)>1:replay(sys.argv[1])
