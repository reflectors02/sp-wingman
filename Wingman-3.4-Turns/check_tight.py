"""Offline checks against the installed Wingman planner. No game keys sent."""
import argparse
from dataclasses import replace
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import launch
import tight


def run(pilot):
    from hold import Frame, Hold
    from follower import Sample, Follower, Observation
    from linkhold import Hold as ResumeHold
    import hold

    assert pilot.Hold is ResumeHold and issubclass(pilot.Hold,Hold)
    assert issubclass(pilot.Follower,Follower) and pilot.Follower is not Follower
    s=Frame(seq=1,game=1.,x=0.,y=800.,z=0.,vx=0.,vy=-27.,vz=100.,
            altitude=800.,pitch=-12.,bank=-73.,heading=0.,throttle=.7,
            pitch_input=0.,roll_input=0.,yaw_input=0.)
    def pitch(cls,side=1,*,fast=True,following=True,link=False,blocked=(),dt=.04,
              turn=10.,bank=-73.,gap=32.,height=30.,descent=-27.,leader=10.):
        frame=replace(s,bank=side*bank,vy=descent)
        h=cls(frame)
        h.fast,h.following,h.link_hold=fast,following,link
        h.slot_alt=h.alt=frame.altitude-height
        h.slot_vy=h.preview_vy=-33.
        h.slot_course_deg=h.hdg=side*gap
        h.turn_rate,h.mac_rate=side*turn,side*leader
        h.track_rate,h.track_span=side*3.5,1.
        taps=h.commands(replace(frame,seq=2,game=1.+dt),1.,blocked)
        return h,taps

    for side in (1,-1):
        old,before=pitch(Hold,side)
        new,after=pitch(pilot.Hold,side)
        assert [x for x in after if x.axis=='throttle']==[x for x in before if x.axis=='throttle']
        p,= [x for x in before if x.axis=='pitch']
        q,= [x for x in after if x.axis=='pitch']
        assert q.direction==p.direction==1 and p.seconds<q.seconds<=.656 and q.seconds>.30
        assert new.coord.mode=='pull' and new.keep_pitch(1) and not new.keep_pitch(-1)
        assert new.due['pitch']>=1.+q.seconds+.2
        assert abs(new.request_bank)>abs(old.request_bank)
        assert new.roll_demand*side>0 and new.request_bank*side<0
        assert new.alt==old.alt and new.slot_alt==old.slot_alt
        # No added pitch when pitch is busy. Never interrupt independent throttle.
        for axes in [('pitch',),('roll',),('pitch','roll','throttle')]:
            item,keys=pitch(pilot.Hold,side,blocked=axes)
            assert not any(x.axis in axes for x in keys)
            assert all(item.due[axis]==0 for axis in axes)
        for params in (dict(fast=False),dict(following=False),dict(link=True),
                       dict(leader=-10.),dict(turn=0.),dict(dt=.27),dict(bank=0.),
                       dict(bank=73.),dict(gap=0.),dict(height=125.),dict(bank=-91.)):
            old,before=pitch(Hold,side,**params)
            check,after=pitch(pilot.Hold,side,**params)
            assert before==after and old.due==check.due and not check.coord.own,params
        # A requested dive with no measured descent must still be entered.
        old,before=pitch(Hold,side,descent=2.)
        check,after=pitch(pilot.Hold,side,descent=2.)
        assert [x for x in before if x.axis=='pitch']==[x for x in after if x.axis=='pitch']
        assert not check.coord.own
        # Exercise rechecks while the old S command is being held.
        for case in ('continue','caught','speed','opposite','link','gap','mode','cross','rollout'):
            item,keys=pitch(pilot.Hold,side)
            assert item.keep_pitch(1)
            if case=='caught':item.slot_course_deg=side*.1
            if case=='speed':item.track_rate=side*32.
            if case=='opposite':item.mac_rate=-side*12.
            if case=='link':item.link_hold=True
            if case=='mode':item.fast=False
            if case=='cross':item.slot_course_deg=None
            if case=='rollout':item.mac_rate=item.turn_rate=0.
            dt=.30 if case=='gap' else .04
            next_s=replace(item.prev,seq=3,game=item.prev.game+dt,pitch_input=-.26)
            assert not item.commands(next_s,1.+dt,('pitch','roll','throttle'))
            assert bool(item.keep_pitch(1))==(case=='continue'),case
        # A measured response lag during the pullout increases existing
        # S pressure only when Windows is also achieving the bank request.
        for bank in (15.,40.):
            frame=replace(s,vy=-26.,vz=125.,bank=-bank*side)
            def pullout(cls):
                obj=cls(frame)
                obj.fast=obj.following=True
                obj.slot_alt=obj.alt=885.
                obj.slot_vy=obj.preview_vy=13.5
                obj.slot_course_deg=obj.hdg=22.*side
                obj.turn_rate=obj.mac_rate=16.5*side
                obj.track_span=1.
                obj.track_rate=9.5*side
                taps=obj.commands(replace(frame,game=1.04,seq=2),1.,('roll','throttle'))
                return obj,taps[0]
            baseline,ordinary=pullout(Hold)
            improved,scheduled=pullout(pilot.Hold)
            assert ordinary.direction==scheduled.direction==1
            if bank==15.:
                assert scheduled==ordinary and not improved.coord.own
            else:
                assert scheduled.seconds>ordinary.seconds and improved.coord.mode=='pullout'
                assert improved.keep_pitch(1)
                assert baseline.request_bank==improved.request_bank
        # Test renewal and interruption entirely against simulated game keys.
        class TestKeys:
            def __init__(self):
                self.held_keys=set()
            def release(self,key=None):
                if key:self.held_keys.discard(key)
                else:self.held_keys.clear()
            def down(self,key):return False
            def focused(self):return True
            def menu(self):return False
            def override(self):return False
            def press(self,key):
                self.held_keys.add(key)
                return True
        kb=TestKeys()
        session=pilot.Session(kb,pilot.profile()[0],True)
        session.fast=True
        session.hold=new
        match=SimpleNamespace(frame=new.prev,probe_seq=new.prev.seq,skew=0.)
        assert session.issue(q,match,1.)=='KeyS'
        assert kb.held_keys=={'KeyS'} and session.releases['pitch'][0]<=1.181
        event=session.responses[-1]
        assert event['turn_mode']=='pull' and event['coordinated_press']==1
        first=replace(new.prev,seq=3,game=1.08,pitch_input=-.21)
        session.observe_probe(first,1.04)
        assert event['result']=='confirmed'
        new.commands(first,1.04,('pitch','roll','throttle'))
        session.review_inputs(1.04)
        assert 1.18<session.releases['pitch'][0]<=1.221
        new.mac_rate=-side*10.
        new.commands(replace(first,seq=4,game=1.12),1.08,('pitch','roll','throttle'))
        session.review_inputs(1.08)
        assert not kb.held_keys and event['release_reason']=='motion changed'
        assert not session.long_inputs and not session.releases
    print('Passed coordinated turns, dive entry, blocked axes, tap renewal, early release, reversals and Classic.')

    for side in (1,-1):
        # Short 3.3 pulses were kept even with a large height deficit.
        # These cases exercise the real Sport planner on both banks.
        def request(bank,vy,path,below,error,rate,progress,gain=30.,blocked=('throttle',)):
            f=replace(s,bank=-side*bank,vy=vy)
            obj=pilot.Hold(f)
            obj.fast=obj.following=True
            obj.slot_alt=obj.alt=f.altitude+below
            obj.slot_vy=obj.preview_vy=path
            obj.slot_course_deg=obj.hdg=side*error
            obj.turn_rate=obj.mac_rate=side*rate
            obj.track_span=1.
            obj.track_rate=side*progress
            obj.roll_response.samples.extend((gain,gain))
            obj.roll_response.gain=gain
            keys=obj.commands(replace(f,seq=2,game=1.04),1.,blocked)
            return obj,{k.axis:k for k in keys}

        for values,mode,limit in [((60.,-18.,-12.,25.,17.,9.,6.),'joint',1.),
                                  ((72.,-14.,-18.,0.,17.,15.,9.),'arc',1.4)]:
            obj,taps=request(*values)
            tap=taps['pitch']
            assert obj.coord.mode==mode and obj.coord.own and tap.direction==1
            assert 0.<obj.coord.base_pitch<tap.seconds<=limit
            assert abs(tap.seconds-obj.coord.proposed)<1e-8 and obj.keep_pitch(1)
            obj.mac_rate=-side*12.
            assert not obj.commands(replace(obj.prev,game=1.08,seq=3),1.04,('roll','pitch','throttle'))
            assert not obj.keep_pitch(1)
            obj,taps=request(*values,blocked=('roll','throttle','pitch'))
            assert not taps and not obj.coord.own
        obj,_=request(72.,-14.,-18.,-30.,17.,15.,9.)
        assert obj.coord.mode!='arc'
        obj,_=request(60.,-18.,-12.,-12.,17.,9.,6.)
        assert obj.coord.mode!='joint'
        start=(6.,0.,0.,0.,1.,14.,.5)
        obj,taps=request(*start)
        assert obj.coord.entry==side and obj.coord.extra_roll>0.
        assert taps['roll'].direction==side and .25<taps['roll'].seconds<=1.20
        fast_roll,_=request(*start,gain=115.)
        assert not fast_roll.coord.entry and not fast_roll.coord.extra_roll
        for interruption in ('reverse','slot','stale','caught'):
            obj,taps=request(*start)
            when=1.08
            bank=obj.prev.bank
            if interruption=='reverse':obj.mac_rate=-side*9.
            elif interruption=='slot':obj.clear_turn()
            elif interruption=='stale':when=1.31
            else:bank=-side*78.
            next_sample=replace(obj.prev,seq=3,game=when,bank=bank,roll_input=side*.2)
            assert not obj.commands(next_sample,when,('roll','pitch','throttle'))
            assert side*obj.roll_demand<=0.,interruption
    print('Passed low turns, descending arcs, slow rolls, slot changes, stale samples and key release.')

    nav=Sample(**dict.fromkeys(Sample._fields,0.))._replace(
        formation='custom',response='Sport',maneuver='FINAL',leader_kmh=360.,
        commanded_kmh=360.,observed_turn_dps=10.,slot_turn_dps=10.,slot_x=-41.,
        slot_z=-96.,slot_altitude_m=800.,steer_heading_deg=1.)
    for side in (1,-1):
        trail=nav._replace(formation='trail',slot_age_s=1.20,observed_turn_dps=side*8.,
                           slot_turn_dps=side*2.,leader_course_deg=(side*4.)%360.,
                           steer_heading_deg=side%360.)
        level=replace(s,bank=0.,heading=0.)
        assert 0.<side*tight.trail_bend(level,trail,30.,0.)<=5.
        assert not tight.trail_bend(level,trail,140.,0.)
        for change in (dict(slot_age_s=.70),dict(maneuver='ALIGN'),dict(response='Classic'),
                       dict(slot_turn_dps=-side*6.),dict(formation='custom'),dict(along_error_m=95.)):
            assert not tight.trail_bend(level,trail._replace(**change),30.,0.)
        exiting=trail._replace(observed_turn_dps=0.,slot_turn_dps=0.,steer_heading_deg=side*4.)
        rolling=replace(level,bank=-side*40.)
        assert -2.<=side*tight.trail_bend(rolling,exiting,30.,side*7.)<0.
        assert not tight.trail_bend(rolling,exiting._replace(steer_heading_deg=side*30.),30.,side*7.)
        angle=math.radians(-side*12.)
        turn=replace(s,heading=(-side*12.)%360.,bank=-side*30.,
                     vx=100.*math.sin(angle),vz=100.*math.cos(angle))
        n=nav._replace(observed_turn_dps=side*10.,slot_turn_dps=side*10.,
                       slot_x=-side*41.,steer_heading_deg=side%360.)
        plan=tight.guide(turn,n)
        assert 0.<side*tight.wrap(plan.steer_heading_deg-n.steer_heading_deg)<=7.00001
        assert 0.<plan.commanded_kmh-n.commanded_kmh<=21.60001
        assert plan._replace(steer_heading_deg=n.steer_heading_deg,commanded_kmh=n.commanded_kmh)==n
        for changes in (dict(slot_x=side*41.),dict(capture_correction_kmh=11.),dict(along_error_m=22.)):
            inside=n._replace(**changes)
            assert abs(tight.guide(turn,inside).commanded_kmh-inside.commanded_kmh)<1e-6
        for changes in (dict(response='Classic'),dict(maneuver='ALIGN'),dict(maneuver='DROP BACK'),
                        dict(slot_age_s=1.2),dict(formation='trail'),dict(slot_turn_dps=-10.*side),
                        dict(observed_turn_dps=0.),dict(lateral_error_m=300.)):
            original=n._replace(**changes)
            assert tight.guide(turn,original)==original
    print('Passed turn geometry, unchanged slot, inside turns, braking, delayed Trail and crossing checks.')

    class Reference:
        def __init__(self):
            self.fast=True
            self.history=[nav]
            self.path=[(0.,SimpleNamespace(t=0.))]
            self.turn_plan=SimpleNamespace(last_speed=100.)
            self.phase='IN FORMATION'
            self.bypass=0
        def step(self,s,obs,*,max_step):
            self.path[-1]=(0.,obs)
            return self.nav
    controller=tight.PrecisionFollower(Reference)()
    last=100.
    for i in range(1,101):
        controller.nav=n if i<=50 else n._replace(observed_turn_dps=0.)
        result=controller.step(turn,SimpleNamespace(t=i*.04))
        speed=result.commanded_kmh/3.6
        assert 99.99999<=speed<=106.00001 and abs(speed-last)<=.480001
        assert controller.turn_plan.last_speed==100.
        if i==50: assert speed>104.
        last=speed
    assert abs(last-100.)<1e-6
    controller.nav=n
    controller.step(turn,SimpleNamespace(t=4.04))
    controller.fast=False
    assert controller.step(turn,SimpleNamespace(t=4.08))==n
    print('Passed speed ramp-up, return, no compounding and response switch checks.')

    o=Observation(1.,0.,200.,800.,0.,100.,0.)
    f=pilot.Follower.from_track(200.,s,hold.HELLCAT,[(0.,o)])
    f.fast=True
    for i in range(1,11):
        next_frame=replace(s,bank=0.,vy=0.,seq=i+1,game=1.+.04*i,z=4.*i,pitch=0.)
        moving=o._replace(t=.04*i,z=200.+4.*i)
        nav=f.step(next_frame,moving)
        f.history.append(nav)
        assert f.tight_speed==f.tight_heading==0. and nav.slot_error_m<.01
    f=f.reacquire(next_frame,[(0.,moving._replace(t=next_frame.game))],same_leader=True)
    assert type(f) is pilot.Follower and f._emitted is None
    assert any('Wingman 3.4' in line for line in f.summary())
    print('Passed straight flight, fresh rejoin and report checks on your installed controller.')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--pairing',type=Path)
    p.add_argument('--base',type=Path)
    a=p.parse_args()
    if a.pairing and (a.pairing/'pilot.py').is_file() and not a.base:
        a.base,a.pairing=a.pairing,None
    pairing=launch.pairing_dir(a.pairing)
    with TemporaryDirectory(prefix='wm_check_') as tmp:
        pilot,_,_=launch.load(pairing,a.base,Path(tmp))
        run(pilot)
        base=pilot.CONTROLLER_ROOT
    sys.stdout.flush()
    # A fresh interpreter isolates the phone test from the first staged panel.
    subprocess.run([sys.executable,'-E','-s','-B',str(launch.HERE/'check_remote.py'),
                    '--pairing',str(pairing),'--base',str(base)],check=True)
    print('Wingman 3.4 checks passed. No game keys sent.')


if __name__=='__main__':
    if not __debug__:raise SystemExit('Run CHECK.cmd with assertions enabled.')
    main()
