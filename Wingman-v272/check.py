"""Exercise the Windows controller with fake keys and simulated SP2 streams only."""
from dataclasses import replace
from pathlib import Path
import tempfile,math,csv
from hold import Frame,wrap
from track import match,decode,Sync,DEST
from pilot import Session,profile,F9
class Fake:
    def __init__(self):
        self.held_keys=set()
        self.focus=True
        self.halt=False
        self.manual=False
        self.history=[]
    def down(self,key):return self.halt and key==F9
    def select_game(self):return self.focus
    def focused(self):return self.focus
    def menu(self):return False
    def override(self):return self.manual
    @property
    def held(self):return next(iter(self.held_keys),None)
    @held.setter
    def held(self,key):self.held_keys=set() if key is None else {key}
    def press(self,key):
        assert self.focus and key not in self.held_keys
        for pair in ({'KeyA','KeyD'},{'KeyW','KeyS'},{'Shift','Control'}):
            assert key not in pair or not pair.intersection(self.held_keys)
        self.history.append(key)
        self.held_keys.add(key)
        return True
    def release(self,key=None):
        if key is None:self.held_keys.clear()
        else:self.held_keys.discard(key)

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
    for scenario in ('timeout','F9','change','jump','close'):
        a=start(s,remote)
        if scenario!='close':a.kb.held='KeyD'
        if scenario=='F9':a.kb.halt=True
        if scenario in ('jump','change','close'):
            f=replace(s,game=1.705,seq=21,z=5)
            m=match(decode(pair(f,(0.,3100.,205.,0.,0.,125.),'a' if scenario=='change' else 'b')),f)
            if scenario=='jump':m.other=(0.,3100.,4000.)
            if scenario=='close':m.separation=35.
            a.packet(m,.04,.04)
        a.tick(3.01 if scenario=='timeout' else .05)
        if scenario in ('timeout','jump'):
            assert a.link and not a.stop and a.kb.held is None,scenario
        elif scenario=='close':
            assert a.hold and not a.pause and not a.link and not a.stop and not a.standby
            assert a.matched.separation==35. and a.latest.seq==21
        else:assert a.stop and a.kb.held is None,scenario
    # The initial separation check still applies before the first activation.
    a=Session(Fake(),profile()[0],True)
    for i in range(1,141):
        t=.04*i
        f=replace(s,seq=i,game=1.+t,z=5.*i)
        m=match(decode(pair(f,(0.,3100.,f.z+200.,0.,0.,125.))),f)
        m.separation=44.99 if i<100 else 45.
        a.tick(t)
        a.packet(m,t,t)
        a.autostart(t)
        if i<100:assert not a.hold and not a.kb.history
    assert a.hold and not a.stop
    parked=(0.,1.,10.,0.,0.,0.)
    a=start(s,parked)
    for n in range(1,101):
        f=replace(s,game=1.665+.04*n,seq=20+n,z=5*n)
        a.tick(.04*n)
        a.packet(match(decode(pair(f,parked)),f),.04*n,.04*n)
    assert not a.stop and not a.route and not a.kb.history
    print('Passed both track orders, timestamp, identity, hold, jump, proximity, F9 and timeout checks.')

def simulate(live=True,side=22.,height=6.,lead=200.,speed=100.,turnrate=0.,leader_speed=None,heading=0.,duration=200.,miss=0,trace=False,drop_axis='throttle',takeover=False,schedule=(),sport=False,turns=None):
    bank=0.
    pitch=.42
    head=heading
    slip=0.
    initial=trim=.65
    throttle_rate=.22
    power_gain=3.4
    disturb=False
    leader_x=side
    leader_z=lead
    angle=0.
    leader_speed=leader_speed or speed
    remote=(leader_x,3100.+height,leader_z,0.,0.,leader_speed)
    # Toy SP2-style response using one flight's approximate rate fits.
    cruise=speed
    def velocity(h,g):
        h,g=map(math.radians,(h+slip,g))
        return speed*math.cos(g)*math.sin(h),speed*math.sin(g),speed*math.cos(g)*math.cos(h)
    vx,vy,vz=velocity(head,pitch-.42)
    s=replace(base,bank=bank,pitch=pitch,throttle=initial,heading=head,vy=vy,vx=vx,vz=vz)
    a=start(s,remote,live)
    a.fast=sport
    changes=iter(schedule)
    change=next(changes,None)
    q=p=u=v=0.
    gamma=pitch-.42
    power=initial
    alt=s.altitude
    x=z=0.
    n=20
    ds=.005
    ignored=set()
    lastkeys=set()
    for j in range(1,int(duration/ds)+1):
        t=j*ds
        if change and t>=change[0]:
            from formation import Formation
            a.select(Formation(*change[1:]))
            change=next(changes,None)
        if takeover:
            a.kb.manual=10.0<=t<14.0
            if t==10.0:before=len(a.kb.history)
        a.tick(t)
        if takeover and 10.0<=t<15.45:
            assert not a.kb.held and len(a.kb.history)==before
        if a.stop:break
        held=a.kb.held_keys
        ignored.intersection_update(held)
        for key in held-lastkeys:
            if miss and key in {'roll':('KeyA','KeyD'),'pitch':('KeyW','KeyS'),'throttle':('Control','Shift')}[drop_axis]:
                ignored.add(key)
                miss-=1
        lastkeys=held.copy()
        codes=a.b.axes(held-ignored)
        if takeover and 10.0<=t<14.0:
            if t<10.18:codes['roll']=1
            if 11.0<=t<11.08:codes['pitch']=1
            codes['throttle']=1 if t<11.5 else 0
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
        if turns is not None:angle+=math.radians(turns(t))*ds
        elif 12<t<35:angle+=math.radians(turnrate)*ds
        ux,uz=leader_speed*math.sin(angle),leader_speed*math.cos(angle)
        leader_x+=ds*ux
        leader_z+=ds*uz
        if j%8==0:
            n+=1
            sample=Frame(n,1.665+t,x,alt,z,vx,vy,vz,alt,pitch,bank,wrap(head),power,-v,u,0.)
            remote=(leader_x,3100.+height,leader_z,ux,0.,uz)
            a.packet(match(decode(pair(sample,remote)),sample),t,t)
            if trace and j%2000==0 and a.route and a.route.history:
                z1=a.route.history[-1]
                print(round(t),*(round(n,1) for n in [z1.along_error_m,z1.lateral_error_m,sample.altitude-3100-height,bank,wrap(head),speed,a.hold.spd,power]),a.route.phase)
            if not schedule and a.route and a.route.first_join and t>a.route.first_join+(115 if takeover else 35):break
    if not a.stop:a.finish('Simulation complete')
    assert a.kb.held is None
    assert live or not a.kb.history
    return a

def automatic():
    # The Mac starts on the runway, then moves and climbs while the
    # Windows plane is already airborne. No speed or alignment matching.
    s=replace(base,heading=0.,vz=90.)
    a=start(s,(500.,2800.,1000.,0.,0.,0.),False)
    for n in range(1,480):
        t=n*.04
        f=replace(s,game=1.665+t,seq=20+n,z=90*t)
        age=max(0.,t-2.)
        v=min(65.,5*age)
        run=2.5*min(13.,age)**2+65*max(0.,age-13.)
        rise=max(0.,age-12.)
        remote=(500.+run,2800.+rise*6,1000.,v,6. if rise else 0.,0.)
        a.tick(t)
        a.packet(match(decode(pair(f,remote)),f),t,t)
        if t<14:assert a.route is None
    assert not a.stop and a.route and not a.kb.history
    assert a.join_time<16 and a.route.phase=='JOINING'
    print('Passed delayed Mac takeoff and automatic approach in preview.')

def regression():
    a=simulate(True,side=70.,height=10.,lead=144.,speed=75.,leader_speed=96.,miss=1)
    assert a.misses==1 and a.route.first_join and a.route.history[-1].slot_error_m<25
    print('Passed automatic speed correction and single missed throttle response.')
    bad=simulate(True,lead=900.,miss=3)
    assert bad.stop=='Three unconfirmed throttle taps' and bad.kb.held is None
    print('Passed repeat throttle failure and key release.')
    for side,height,lead,head in [(-540.,90.,1240.,65.),(450.,-90.,-1250.,0.),(950.,45.,800.,-150.)]:
        a=simulate(True,side,height,lead,100.,.25,100.,head,595.)
        assert a.route.first_join and a.route.phase=='IN FORMATION',a.stop
        print('Reached formation in %.1f simulated seconds, final error %.1f m'%(a.route.first_join,a.route.history[-1].slot_error_m))
    with tempfile.TemporaryDirectory() as td:
        dest=Path(td)
        a.save(dest,demo=True)
        with next(dest.glob('*-inputs.csv')).open() as f:
            events=list(csv.DictReader(f))
            assert len(events)==a.taps
            assert sum(row['result']=='confirmed' for row in events)==a.successes
        assert 'SIMULATED EXAMPLE' in next(dest.glob('*.html')).read_text(encoding='utf-8')
        file=next(p for p in dest.glob('*.csv') if 'hold' not in p.name and 'inputs' not in p.name)
        with file.open() as f:
            rows=list(csv.reader(f))
            assert len(rows)==len(a.rows)+1 and all(len(row)==len(rows[0]) for row in rows)

def marker_tests():
    from windows_keys import VK
    class Game(Fake):
        rollkey=0
        def down(self,k):return k==self.rollkey
    parked=replace(base,heading=0.,vz=0.)
    remote=(100.,3100.,100.,0.,0.,0.)
    for tag,flag,opp,pattern,verified in [
        ('a','unknown','unknown','correct',True),
        ('b','unknown','unknown','correct',True),
        ('b','hint','hint','correct',True),
        ('a','unknown','hint','correct',True),
        ('b','unknown','unknown','axis_only',False),
        ('b','unknown','unknown','keys_only',False),
        ('b','unknown','unknown','focus_lost',False),
        ('b','unknown','unknown','wrong',False),
        ('a','unknown','unknown','respawn',False)]:
        kb=Game()
        a=Session(kb,profile()[0],True)
        def send(n,roll=0.,speed=0.):
            s=replace(parked,seq=n+1,game=1+.04*n,roll_input=roll,vz=speed)
            r=decode(pair(s,remote,tag,flag))
            r[('a' if tag=='b' else 'b')+'_flag']=opp
            if pattern=='respawn' and n>50:r['a_id']=-9
            a.packet(match(r,s),n*.04,n*.04)
        for i in range(100):
            axis=(0,-1,0,1,0)[i//20]
            kb.rollkey={0:0,-1:VK['KeyA'],1:VK['KeyD']}[axis] if pattern!='axis_only' else 0
            kb.focus=pattern!='focus_lost'
            send(i,0 if pattern=='keys_only' else -axis if pattern=='wrong' else axis)
        assert not kb.history and not a.hold
        assert a.idcheck.valid(a.matched)==verified,(pattern,a.status)
        kb.focus=True
        for n in range(100,190):send(n,0,min(100.,(n-100)*1.5))
        assert a.arm(189*.04)==verified,(tag,pattern,a.status)
        if verified:
            a.kb.held='KeyA'
            changed=replace(a.matched,key=(-99,*a.matched.key[1:]),
                frame=replace(a.latest,seq=191,game=a.latest.game+.04))
            a.packet(changed,7.60,7.60)
            assert a.stop=='Aircraft identity changed' and not a.kb.held
    r=decode(pair(parked,remote,'b','unknown'))
    r['a_flag']='local'
    try:match(r,parked)
    except ValueError as e:assert 'ID CONFLICT' in str(e)
    else:raise AssertionError('explicit conflict accepted')
    print('Passed missing markers, conflicting hints, control confirmation, focus, respawn and explicit conflict.')


def response_tests():
    from hold import Tap
    s=replace(base,heading=0.)
    remote=(0.,3100.,200.,0.,0.,125.)
    a=start(s,remote)
    m=a.matched
    # Reusing the probe sequence that preceded a tap cannot confirm it.
    a.begin_tap(m,Tap('roll',1,.042),'KeyD',.2)
    a.observe_probe(replace(s,seq=m.probe_seq,game=m.frame.game,roll_input=.25),.21)
    assert a.pending and not a.successes
    # The only nonzero reading occurs between two matched Pair samples.
    a.observe_probe(replace(s,seq=21,game=m.frame.game+.04,roll_input=.13),.24)
    a.observe_probe(replace(s,seq=22,game=m.frame.game+.08,roll_input=0.),.28)
    assert not a.stop and not a.pending and a.successes==1
    assert a.responses[0]['samples']==1 and a.responses[0]['result']=='confirmed'
    a.begin_tap(m,Tap('pitch',1,.05),'KeyS',.5)
    a.kb.held='KeyS'
    a.observe_probe(replace(s,seq=23,game=m.frame.game+.12,pitch_input=.22),.54)
    assert a.stop=='Unexpected pitch input direction' and a.kb.held is None
    for axis in ['roll','pitch']:
        for misses in [1,2,3]:
            a=simulate(side=360,height=90,lead=1200,miss=misses,drop_axis=axis,duration=180)
            assert a.timed_out[axis]==misses and len(a.responses)==a.taps
            if misses<3:
                assert a.route.first_join and a.route.phase=='IN FORMATION'
                assert a.streak[axis]==0
            else:
                assert a.stop=='Three unconfirmed '+axis+' taps' and a.kb.held is None
    print('Passed skipped Probe sample, stale data, opposite input, isolated and repeated roll/pitch misses.')


def takeovers():
    class Pilot(Fake):
        def __init__(self):
            super().__init__()
            self.chat=False
        def menu(self):return self.chat

    for flight_speed,bank,pitch in [(21.,65.,35.),(118.,0.,0.),(275.,-83.,-37.)]:
        kb=Pilot()
        a=Session(kb,profile()[0],True)
        # Start in flight at arbitrary speed/attitude. Activate with no hotkey.
        def send(n):
            t=n*.04
            s=replace(base,seq=n+1,game=t+100,z=t*flight_speed,vz=flight_speed,
                      heading=0.,bank=bank,pitch=pitch)
            r=(0.,s.y,200.+t*flight_speed,0.,0.,flight_speed)
            a.tick(t)
            a.packet(match(decode(pair(s,r)),s),t,t)
            a.autostart(t)
        kb.manual=True
        for n in range(96):send(n)
        assert not a.hold and not kb.history
        kb.manual=False
        for n in range(96,139):send(n)
        assert a.hold and a.route and not a.stop,(a.stop,a.status)
        # Take over while a command is in flight, including its feedback timer.
        if not a.pending:
            from hold import Tap
            a.begin_tap(a.matched,Tap('roll',1,.06),'KeyD',5.52)
        kb.held='KeyD'
        a.releases['roll']=(5.59,'KeyD')
        kb.manual=True
        count=len(kb.history)
        for n in range(139,179):send(n)
        assert a.route.phase=='MANUAL' and not kb.held and not a.pending and a.misses==0
        kb.manual=False
        for n in range(179,204):send(n)
        assert len(kb.history)==count and a.handback is not None
        kb.manual=True
        send(204)
        kb.manual=False
        for n in range(205,241):send(n)
        assert a.handback is not None and not a.stop and len(kb.history)==count
        for n in range(241,245):send(n)
        assert a.handback is None and a.route.phase=='REJOINING' and not a.stop
        kb.focus=False
        for n in range(245,260):send(n)
        assert not kb.held and a.handback is not None
        kb.focus=True
        kb.chat=True
        send(260)
        kb.chat=False
        for n in range(261,310):send(n)
        assert a.pause and a.handback and not kb.held
        kb.halt=True
        a.tick(12.4)
        assert a.stop=='F9 stop'
    print('Passed automatic startup at 76, 425 and 990 km/h, manual takeover, rejoin, pause and F9.')

def departures():
    kb=Fake()
    a=Session(kb,profile()[0],True)
    # Stationary start, level taxi, then climb. No inputs before takeoff.
    for n in range(260):
        t=n*.04
        travel=max(0.,t-2.)
        rise=max(0.,t-6.)
        y=5+rise*7
        s=replace(base,seq=n+1,game=t+1,z=4*travel**2,vz=8*travel,
                  y=y,altitude=y,vy=7 if rise else 0.,heading=0.,pitch=35.,bank=48.)
        r=(300.,3.,0.,0.,0.,0.)
        a.tick(t)
        a.packet(match(decode(pair(s,r)),s),t,t)
        a.autostart(t)
        if t<7.8:assert not a.hold and not kb.history
        if a.hold:break
    assert a.hold and not a.route and not a.stop
    print('Passed parked start, runway movement, climbing turn takeover and waiting for Mac.')


if __name__=='__main__':
    import key_test,axes_test,session_test
    key_test.run()
    axes_test.run()
    session_test.run()
    import installer_test,public_test
    installer_test.run()
    public_test.run()
    import continuity_test,braking_test,rejoin_test
    continuity_test.run()
    braking_test.run()
    rejoin_test.run()
    import roster_test,spawn_test
    roster_test.run()
    import ownership_test,flight_roster_test
    ownership_test.run()
    flight_roster_test.run()
    spawn_test.run()
    import centering_test
    centering_test.run()
    import pitch_offset_test
    pitch_offset_test.run()
    import pause_test
    pause_test.run()
    import altitude_test
    altitude_test.run()
    import climb_test
    climb_test.run()
    import dive_test
    dive_test.run()
    import steep_test
    steep_test.run()
    import coordinated_test,sport_test
    coordinated_test.run()
    import completion_test
    completion_test.run()
    import maneuver_test
    maneuver_test.run()
    import matching_test
    matching_test.run()
    import rollout_test
    rollout_test.run()
    sport_test.run()
    import turn_test
    turn_test.run()
    import navigation_test
    navigation_test.run()
    import formation_test
    formation_test.run()
    from recovery_test import run_checks
    run_checks()
    departures()
    takeovers()
    response_tests()
    marker_tests()
    tests()
    automatic()
    regression()
    flight=simulate(takeover=True,duration=140)
    assert flight.manual_count==1 and not flight.kb.held
    assert any(row[7]=='MANUAL' for row in flight.diag)
    assert any(row[7]=='REJOINING' for row in flight.diag)
    assert flight.route.phase=='IN FORMATION', (flight.stop,flight.route.phase)
    print('Passed simulated in-flight intervention and automatic return.')
    print('Passed. Simulations only. No Windows key events sent.')
