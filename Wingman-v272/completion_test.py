"""Reproduce the Sport turn exit using synthetic SimplePlanes 2 frames."""
import math
from dataclasses import replace

from check import base,start
from formation import Formation
from hold import Hold,wrap

def turning(side,steps=15):
    # Start just across north. Windows is still steeply banked, below
    # the slot and climbing when the Mac straightens and starts down.
    course=(-side*7.)%360.
    rad=math.radians(course)
    frame=replace(base,game=0.,bank=-side*79.,vx=126.*math.sin(rad),
                  vz=126.*math.cos(rad),vy=17.,heading=course)
    h=Hold(frame)
    h.following=h.fast=True
    h.hdg=wrap(course+side*40.)
    h.alt=h.slot_alt=frame.altitude+3.
    h.slot_course_deg=(course+side*32.)%360.
    h.slot_vy=9.
    h.preview_vy=-3.
    h.turn_rate=h.mac_rate=side*21.
    for i in range(1,steps+1):
        h.commands(replace(frame,seq=i+1,game=.04*i),.04*i,('pitch',))
    h.turn_rate=h.mac_rate=0.
    return h

def step(h,dt=.04,block=False,**values):
    s=replace(h.prev,game=h.prev.game+dt,seq=h.prev.seq+1,**values)
    taps=h.commands(s,s.game,('pitch',) if block else ())
    return next((t for t in taps if t.axis=='pitch'),None)

def mirrored(side):
    h=turning(side)
    assert not h.completion.guard and not h.completion.pull
    tap=step(h)
    assert abs(h.course_error-side*32.)<.01
    assert h.completion.guard==1. and h.completion.pull>.9
    assert tap and tap.direction==1 and tap.seconds>.18 and h.keep_pitch(1)
    # A large steering error can remain after alignment. It belongs to
    # the spacing controller. Do not keep pulling toward that heading.
    h.slot_course_deg=(h.prev.heading+side*1.)%360.
    step(h)
    assert not h.completion.guard and not h.keep_pitch(1) and h.completion.side==0
    h=turning(side)
    assert step(h,block=True) is None and h.completion.pull
    h.mac_rate=-side*12.
    step(h)
    assert not h.completion.guard and not h.keep_pitch(1)
    # Do not add pull when the current rate already finishes the turn.
    h=turning(side)
    h.track_rate=side*31.
    step(h)
    assert h.completion.guard and not h.completion.pull
    for case in ('unarmed','short','link','classic','missing','gap','steer',
                 'reverse','rollout','opposite','height','normal','inverted'):
        h=turning(side,0 if case=='unarmed' else 5 if case=='short' else 15)
        kwargs={}
        if case=='link':h.link_hold=True
        if case=='classic':h.fast=False
        if case=='missing':h.slot_course_deg=None
        if case=='gap':kwargs['dt']=.24
        if case=='steer':h.hdg=h.prev.heading-side*30.
        if case=='reverse':h.turn_rate=-side*11.
        if case=='rollout':kwargs['bank']=-side*18.
        if case=='opposite':kwargs['bank']=side*79.
        if case=='inverted':kwargs['bank']=-side*149.
        if case=='height':h.alt=h.slot_alt=h.prev.altitude-90.
        if case=='normal':h.slot_course_deg=h.prev.heading
        tap=step(h,**kwargs)
        assert not h.completion.guard and not h.completion.pull,case
        if case in ('short','missing','height','normal'):
            assert tap and tap.direction==-1,case
    h=turning(side)
    for _ in range(130):step(h,block=True)
    assert not h.completion.side and not h.completion.pull

def reset_cases():
    for action in ('formation','mode','outage','pause','manual'):
        a=start(replace(base,heading=0.),(0.,3100.,200.,0.,0.,125.))
        a.fast=True
        a.hold=turning(1)
        step(a.hold,block=True)
        assert a.hold.completion.pull
        if action=='formation':a.select(Formation('left',150))
        if action=='mode':a.set_response(False)
        if action=='outage':a.drop_tap()
        if action=='pause':a.set_pause(True,.5)
        if action=='manual':a.yield_controls(.5)
        assert not a.hold.completion.side and not a.hold.completion.guard,action

def run():
    for side in (-1,1):mirrored(side)
    reset_cases()
    print('Passed mirrored turn completion, course wrap, release, reversal, height and resets.')

if __name__=='__main__':run()
