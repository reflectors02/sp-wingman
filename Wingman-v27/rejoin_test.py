"""Same-side reacquisition checks using synthetic SimplePlanes 2 telemetry."""
from dataclasses import replace
from math import cos,radians,sin
from check import base
from follower import Observation,Follower
from formation import Formation
from hold import HELLCAT


def pose(t,sign,front,side,angle,delta,closing=0.):
    # Use a heading near north so wraparound is covered in both directions.
    a=radians(angle)
    rate=radians(-sign*delta)
    forward=102.+closing
    lateral=forward*sin(rate)/cos(rate)
    o=Observation(t,0.,t*102.,base.altitude,angle,102.)
    s=replace(base,game=t,heading=(angle-sign*delta)%360.,
              x=front*sin(a)+sign*side*cos(a),z=o.z+front*cos(a)-sign*side*sin(a),
              vx=forward*sin(a)+lateral*cos(a),vz=forward*cos(a)-lateral*sin(a))
    return s,o


def run():
    for sign in (-1,1):
        form=Formation('left' if sign<0 else 'right',100)
        angle=(2.*sign)%360.
        s,o=pose(0.,sign,0.,100.,angle,0.)
        f=Follower.from_track(200,s,HELLCAT,[(0.,o)])
        f.fast=True
        f.select(form)
        s,o=pose(.04,sign,0.,100.,angle,0.)
        f.history.append(f.step(s,o))
        assert f.join.stage=='FINAL'
        # Two short gaps from the same pass, mirrored across the Mac's course.
        for t,front,side,delta in [(1.4,107.,138.,4.7),(2.7,106.,92.,10.7)]:
            s,o=pose(t,sign,front,side,angle,delta)
            resumed=f.reacquire(s,[(0.,o)],same_leader=True)
            assert resumed.join.stage=='FINAL' and resumed.phase=='REJOINING'
            assert resumed.history is f.history and resumed.settled is None
            assert resumed.turn_plan.last_speed is None and resumed.last_aim is None
            s2=replace(s,game=t+.04,x=s.x+.04*s.vx,z=s.z+.04*s.vz)
            o2=o._replace(t=t+.04,x=o.x+4.08*sin(radians(angle)),z=o.z+4.08*cos(radians(angle)))
            n=resumed.step(s2,o2)
            assert n.maneuver=='FINAL' and n.along_error_m>100.
            resumed.history.append(n)
            f=resumed

        def stage(side=100.,front=107.,delta=0.,gap=1.,same=True,closing=0.):
            s,o=pose(f.history[-1].leader_time_s+gap,sign,front,side,angle,delta,closing)
            new=f.reacquire(s,[(0.,o)],same_leader=same)
            new.join.aim(new.form,s,o)
            return new.join.stage

        # Re-plan for a replacement leader, a long interruption, an
        # impending crossing, a large overrun or a changed request.
        assert stage()=='FINAL'
        assert stage(same=False)=='DROP BACK'
        assert stage(gap=15.)=='DROP BACK'
        assert stage(side=-100.)=='DROP BACK'
        assert stage(side=55.,delta=13.)=='DROP BACK'
        assert stage(delta=25.)=='DROP BACK'
        assert stage(front=280.)=='DROP BACK'
        assert stage(closing=30.)=='DROP BACK'
        f.phase='MANUAL'
        assert stage()=='DROP BACK'
        f.phase='REJOINING'
        f.select(Formation(form.mode,110))
        assert stage()=='DROP BACK'
        f.select(Formation('right' if sign<0 else 'left',100))
        assert stage()=='DROP BACK'
        f.select(Formation('trail',200))
        assert stage()=='DROP BACK'
    print('Passed repeated same-side reconnects, mirrored overshoots, crossing and change-of-leader checks.')


if __name__=='__main__':run()
