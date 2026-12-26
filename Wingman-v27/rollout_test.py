"""Game motion regression tests. No external recording, OS input or network."""
from dataclasses import replace
import math
from check import base
from follower import Follower,Observation
from formation import Formation
from hold import Hold,HELLCAT
from recovery import Rollout,DivePower


def exit_pass(sign,fast=True):
    # Both signs cross north. Start in a steady turn at the assigned
    # point. Level the leader while the PC is still in the old bend.
    def o(i):
        t=i*.04
        a=math.radians(sign*(-18.+12.*min(t,2.)))
        radius=100./math.radians(sign*12.)
        straight=max(0.,t-2.)*100.
        return Observation(t,-radius*math.cos(a)+straight*math.sin(a),
                           radius*math.sin(a)+straight*math.cos(a),
                           1400.,math.degrees(a)%360.,100.)
    def local(i):
        q=o(i-40)
        a=math.radians(q.course)
        return replace(base,seq=i+1,game=i*.04,heading=q.course,vx=100.*math.sin(a),
                       vz=100.*math.cos(a),x=q.x,z=q.z,y=q.altitude,
                       altitude=q.altitude,bank=-sign*54.)
    history=[(4.*i,o(i)) for i in range(-80,1)]
    f=Follower.from_track(160,local(0),HELLCAT,history)
    f.fast=fast
    early=[]
    for i in range(1,86):
        n=f.step(local(i),o(i))
        f.history.append(n)
        assert n.maneuver=='FINAL' and n.slot_error_m<.05
        if i<50:assert abs(f.rollout.adjustment)<.01
        if abs(f.rollout.adjustment)>.5:
            assert sign*f.rollout.adjustment<0.
            early.append(i)
    assert bool(early)==fast
    if fast:
        assert 50<early[0]<80  # PC reaches the exit at step 90
        f.select(Formation('right',100))
        assert not f.rollout.adjustment and f.rollout.previous is None
        f.history.append(f.step(local(86),o(86)))
        assert not f.rollout.adjustment


def roll_checks(sign):
    r=Rollout()
    # 50 degrees bank, 13 degrees of turn remaining, approaching a straight.
    args=[-sign*50.,sign*10.,sign*15.,sign*1.,sign*13.,0.,1.4,5.]
    assert sign*r.anticipate(*args)<0. and r.seconds>2.
    # The same bank needs no early exit on a fast rolling aircraft.
    r.gain=120.
    assert r.anticipate(*args)==args[2]
    r.reset()
    for k,v in ((3,args[2]),(4,55.*sign),(7,90.),(5,11.*sign),
                (1,-sign*9.),(2,-sign*10.),(6,0.)):
        trial=args.copy()
        trial[k]=v
        assert r.anticipate(*trial)==trial[2] and not r.adjustment
    s=replace(base,bank=-sign*54.,roll_input=-sign)
    r.observe(s,.04)
    r.observe(replace(s,bank=-sign*51.),.04)
    assert r.gain>30.
    # Once response is known, keep rolling through a strong correction.
    h=Hold(s)
    h.fast=h.following=True
    h.roll_response.samples.extend([30.,30.])
    h.roll_response.gain=35.
    h.turn_rate=-sign*5.
    fresh=replace(s,roll_input=0.,game=s.game+.04,vx=sign*.9)
    k=next(x for x in h.commands(fresh,.04) if x.axis=='roll')
    assert h.unwind>0. and k.direction==-sign and k.seconds>.5
    assert not h.commands(replace(fresh,game=fresh.game+.04),.08,
                          ('pitch','roll','throttle')) and not h.unwind


def power_checks():
    p=DivePower()
    # A rapidly accelerating target and a real horizontal speed deficit.
    for i in range(25):
        demand=p.update(.04,108.+i*.32,18.,11.,-55.)
    assert demand>0. and p.trend>6. and p.adjustment>0.
    assert p.update(.04,116.,-5.,8.,-40.)<0. and not p.adjustment
    for i in range(25):p.update(.04,116.-i*.32,10.,7.,-40.)
    assert not p.adjustment and p.trend< -6.
    p.update(.32,114.,6.,0.,0.)
    assert not p.trend and not p.adjustment
    # Unchanged steady, climbing, decelerating and near-target cases.
    for vy,delta,accel in ((0.,20.,8.),(45.,15.,9.),(-50.,9.,-3.),(-40.,.4,7.)):
        assert p.update(.04,114.,delta,accel,vy)==delta-4.7*accel
    # Feed the entire scheduler a rising target and a simulated pullout.
    s=replace(base,heading=0.,vy=-62.,vz=90.,throttle=.7)
    h=Hold(s)
    h.fast=h.following=True
    h.slot_vy=-55.
    keys=[]
    for i in range(1,55):
        t=.04*i
        h.spd=112.+7.*t
        sample=replace(s,game=s.game+t,vz=90.+10.*t,vy=-62.+6.*t)
        keys.extend(k.direction for k in h.commands(sample,t,('roll','pitch')))
    assert len(keys)>3 and set(keys)=={1}
    h.link_hold=True
    h.commands(replace(sample,game=sample.game+.04),t+.04)
    assert not h.power.adjustment and h.power.last is None


def run():
    for sign in (-1,1):
        exit_pass(sign)
        exit_pass(sign,False)
        roll_checks(sign)
    power_checks()
    print('Passed mirrored Trail exits, measured roll response, mode resets and moving-target dive power.')


if __name__=='__main__':run()
