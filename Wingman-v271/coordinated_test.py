"""Synthetic SP2 banked descents. No game, keyboard or data files needed."""
from dataclasses import replace
import math
from hold import Frame,Hold


def trial(sign,progress=-2.,bank=59.,rate=12.,heading=36.,vy=-20.,slot=-44.,
          below=-12.,fast=True,block=False,link=False,steps=30,height=750.,preview=None):
    # Rotate the velocity vector across 359/0. Body yaw stays fixed so
    # these checks would fail if the controller differentiated nose angle.
    def sample(i):
        t=.04*i
        angle=math.radians(sign*progress*(t-.55))
        y=height+t*vy
        return Frame(i,t,0.,y,0.,120.*math.sin(angle),vy,120.*math.cos(angle),
                     y,0.,-sign*bank,0.,.5,0.,0.,0.)
    h=Hold(sample(0))
    h.following,h.fast,h.link_hold=True,fast,link
    h.turn_rate=sign*rate
    h.hdg=sign*heading
    h.slot_vy=slot
    h.preview_vy=preview
    for i in range(1,steps+1):
        s=sample(i)
        h.alt=s.altitude+below
        taps=h.commands(s,s.game,('pitch',) if i<steps or block else ())
    assert abs(h.track_rate-sign*progress)<.04
    return h,next((v for v in taps if v.axis=='pitch'),None)


def run():
    for side in (-1,1):
        # Same steep descent as the failed left turn, also mirrored.
        h,tap=trial(side)
        assert h.turn_guard==h.turn_pull==1. and h.request_vy< -40.
        assert 75.<-side*h.request_bank<90.
        assert tap and tap.direction==1 and .045<=tap.seconds<=.100
        deep,tap=trial(side,bank=73.)
        assert deep.turn_guard and tap and tap.direction==1 and tap.seconds<=.125
        # Stronger curvature asks for more bank. Pulling out eases it.
        assert abs(trial(side,rate=24.)[0].request_bank)>abs(h.request_bank)
        assert abs(trial(side,rate=0.)[0].request_bank)<abs(h.request_bank)
        assert abs(trial(side,height=135.)[0].request_bank)<abs(h.request_bank)
        pulling,tap=trial(side,slot=-6.,vy=-34.,below=-40.)
        assert abs(pulling.request_bank)<abs(h.request_bank) and tap.direction==1
        guarded,tap=trial(side,vy=-2.)
        assert guarded.turn_guard==1. and not guarded.turn_pull and tap is None
        high,tap=trial(side,below=-150.)
        assert high.turn_guard==1. and not high.turn_pull and tap is None
        assert trial(side,block=True)[1] is None
        assert trial(side,rate=0.)[0].turn_guard==1.
        assert 0.<trial(side,progress=7.)[0].turn_guard<1.
        # A normal dive, a matched turn, roll reversal, rollout or mode
        # change leaves the ordinary nose-down command available.
        for settings in (dict(bank=0.),dict(progress=11.),dict(progress=11.,steps=4),dict(bank=-58.),
                         dict(heading=0.,rate=0.),dict(link=True),
                         dict(fast=False,vy=2.)):
            other,tap=trial(side,**settings)
            assert not other.turn_guard and not other.turn_pull
            assert abs(other.request_bank)<90.
            if not other.fast:assert abs(other.request_bank)<=30.
            if other.link_hold:assert other.request_vy==-11. and tap.direction==1
            else:assert tap and tap.direction==-1,settings
        # A real pullout must retain full pitch authority.
        for slot in (-15.,28.):
            other,tap=trial(side,slot=slot,vy=-43.)
            assert not other.turn_guard and not other.turn_pull
            assert tap and tap.direction==1 and tap.seconds>.14
        # A stale or motionless sample cannot carry a measured deficit
        # across an interruption.
        for stop in (False,True):
            h,_=trial(side)
            frame=replace(h.prev,game=1.24,vx=0.,vz=0.) if stop else replace(h.prev,game=2.)
            h.commands(frame,frame.game)
            assert not h.track_rate and not h.turn_guard and not h.turn_pull
    print('Passed mirrored banked dives, course wrap, turn response, rollout, pullout and interruption.')


if __name__=='__main__':run()
