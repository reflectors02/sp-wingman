"""Offline regressions for Sport. This module uses simulated keys exclusively."""
from dataclasses import replace
import math
from check import base, start
from follower import Follower, Observation
from formation import Formation
from hold import HELLCAT, Hold, Tap
from pilot import STAMP


def tracking(rate,vy):
    s=replace(base,altitude=5300.,y=5300.,game=0.,heading=0.,vz=100.,vy=vy)
    o=Observation(0.,0.,0.,5300.,0.,100.)
    f=Follower.from_track(200,s,HELLCAT,[(0.,o)])
    f.fast=True
    f.select(Formation('right',100))
    x=z=0.
    for i in range(1,71):
        t=i*.04
        a=math.radians(rate*t)
        x+=4.*math.sin(a)
        z+=4.*math.cos(a)
        s=replace(s,game=t,x=x,z=z,y=5300.+t*vy,altitude=5300.+t*vy,
                  heading=rate*t%360.,vx=100.*math.sin(a),vz=100.*math.cos(a))
        n=f.step(s,o._replace(t=t,x=x,z=z,altitude=s.y,vertical=vy,course=s.heading))
        f.history.append(n)
    assert abs(n.slot_vy_mps-vy)<.01 and abs(n.observed_turn_dps-rate)<.01
    assert abs(n.slot_turn_dps-rate)<.01
    h=Hold(s)
    h.following=h.fast=True
    h.slot_vy=h.preview_vy=n.slot_vy_mps
    h.turn_rate=n.slot_turn_dps
    h.spd=100.
    keys=h.commands(replace(s,game=s.game+.04),.04)
    assert abs(h.request_vy-vy)<.01 and not h.vertical.recovery
    assert 75.<-math.copysign(1.,rate)*h.request_bank<90.
    assert all(t.axis!='throttle' for t in keys),keys


def feedback(action,axis='pitch'):
    a=start(replace(base,heading=0.),(0.,3100.,200.,0.,0.,125.))
    a.fast=a.hold.fast=a.hold.following=True
    key=a.issue(Tap(axis,-1,.65),a.matched,.04)
    assert key in a.kb.held_keys
    q=a.pending[axis]
    assert abs(a.releases[axis][0]-(.04+STAMP))<1e-6
    a.hold.pitch_demand=a.hold.roll_demand=-40.
    if action=='unconfirmed':
        a.review_inputs(.08)
        a.control_state(.04+STAMP+.001)
        assert q['release_reason']=='feedback expired'
    else:
        a.observe_probe(replace(a.latest,seq=23,game=1.745,pitch_input=.3,roll_input=-.3),.08)
        assert q['result']=='confirmed'
        a.review_inputs(.08)
        assert abs(a.releases[axis][0]-(.08+STAMP))<1e-6
        if action=='reversal':
            a.hold.pitch_demand=a.hold.roll_demand=20.
            a.review_inputs(.12)
            assert q['release_reason']=='motion changed' and q['held_ms']==80.
        elif action=='finish':
            for i in range(3,18):
                a.review_inputs(.04*i)
                assert key in a.kb.held_keys
            a.control_state(.691)
            assert q['release_reason']=='completed' and q['held_ms']==651.
        elif action=='manual':
            a.kb.manual=True
            a.control_state(.12)
        elif action=='pause':
            a.pause=True
            a.control_state(.12)
        elif action=='stop':
            a.kb.halt=True
            a.tick(.12)
            assert a.exit_requested
        elif action=='outage':
            a.control_state(.08+STAMP+.001)
            assert q['release_reason']=='feedback expired'
    assert not a.kb.held_keys and not a.long_inputs and not a.releases


def run():
    for v in (-150.,150.):
        for rate in (-27.,27.):tracking(rate,v)
    for axis in ('roll','pitch'):
        for action in ('unconfirmed','reversal','finish','manual','pause','stop','outage'):
            feedback(action,axis)
    print('Passed Sport rate matching, horizontal throttle, monitored roll and pitch, handback and interruption.')


if __name__=='__main__':run()
