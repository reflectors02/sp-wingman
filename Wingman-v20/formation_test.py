"""Geometry, switches, shortcuts and same-player reconnect regressions."""
from check import *
from formation import Formation,relative
from follower import Follower,Observation
from panel import Panel
from hold import HELLCAT

def run():
    for bad in [('bad',80),('right',0),('left',55),('left',65),('left',310),('trail',60.)]:
        try:Formation(*bad)
        except ValueError:pass
        else:raise AssertionError(bad)
    for heading in (0,45,90,170,270,359):
        a=math.radians(heading)
        for mode in ('left','right'):
            f=Formation(mode,80)
            s=replace(base,game=1,heading=heading,x=math.cos(a)*f.offset,z=-math.sin(a)*f.offset)
            o=Observation(1,0.,0.,s.altitude,heading,90.)
            route=Follower.from_track(200,s,HELLCAT,[(0,o)])
            route.select(f)
            nav=route.step(replace(s,game=1.04),o._replace(t=.04))
            assert nav.slot_error_m<.001
            assert abs(relative(s,o)[1]-f.offset)<.001
            fresh=route.reacquire(s,[(0,o)])
            assert fresh.form==f
    print('Passed side orientation at six headings, spacing validation and recovery selection.')
    class Keyboard(Fake):
        key=0
        def down(self,k):return self.key==k
    k=Keyboard()
    session=Session(k,profile()[0],True)
    ui=Panel()
    for key,expected in [(0x74,'left'),(0x76,'right'),(0x75,'trail')]:
        k.key=key
        ui.poll(session,1.)
        assert session.form.mode==expected
    k.focus=False
    k.key=0x74
    ui.poll(session,2.)
    assert session.form.mode=='trail'
    ui.commands.put(Formation('left',80))
    ui.poll(session,3.)
    assert ui.sizes==dict(trail=200,left=80,right=80)
    assert session.form==Formation('left',80)
    print('Passed keyboard focus, left/trail/right switching and shared side spacing.')
    for changes,duration,turn in [([(0,'left',100),(95,'right',100),(205,'trail',80)],300,0),
                                   ([(0,'right',60),(110,'left',60)],210,.45)]:
        a=simulate(side=0.,height=0.,lead=200.,turnrate=turn,duration=duration,schedule=changes)
        assert a.stop=='Simulation complete' and a.route.phase=='IN FORMATION',a.stop
        assert a.closest>=40
        items=list(zip(a.route.history,a.diag))
        for _,mode,n in changes:
            held=[r for r,d in items if r.formation==mode and d[7]=='IN FORMATION']
            assert held and abs(held[-1].separation_m-n)<20,(mode,n)
        # Crossing must occur behind the Mac. Use the leader's heading at each sample.
        across=[]
        for r,row in zip(a.route.history,a.rows):
            fwd,side=relative(Frame(*row[1:17]),Observation(r.leader_time_s,r.leader_x,r.leader_z,
                               r.leader_altitude_m,r.leader_course_deg,r.leader_kmh/3.6))
            if r.formation==changes[1][1] and abs(side)<10:across.append(fwd)
        assert across and max(across)<-95,max(across,default=None)
        print('Passed',changes,'closest gap %.1f m, nearest centre crossing %.1f m aft'%(a.closest,-max(across)))
