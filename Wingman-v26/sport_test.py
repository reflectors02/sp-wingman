"""Game-only regressions for the outside of a turn, capture and speed pacing."""
from dataclasses import replace
from math import sin,cos,radians
from check import base
from formation import Formation
from follower import Follower,Observation
from hold import HELLCAT
from sport import TurnPlan


def bend(sign, fast=True, outside=True):
    # The held PC states deliberately fall behind the rotation. Record
    # true errors independently of the requested temporary setback.
    lane=60*sign*(1 if outside else -1)
    s=replace(base,heading=0.,x=lane,vz=120.,game=0.)
    obs=Observation(0.,0.,0.,s.altitude,0.,120.)
    f=Follower.from_track(200,s,HELLCAT,[(0.,obs)])
    f.select(Formation('left' if lane<0 else 'right',60))
    f.fast=fast
    for i in range(1,600):
        t=i*.04
        angle=-sign*min(50.,max(0.,10.*(t-2.)))
        rad=radians(angle)
        obs=obs._replace(t=t,x=obs.x+4.8*sin(rad),z=obs.z+4.8*cos(rad),course=angle%360)
        # Stay near the assigned side. Heading lags on entry and catches
        # up on roll-out. This exercises both 359/0 and 0/359 transitions.
        own=-sign*min(50.,max(0.,10.*(t-4.5)))
        dx,dz=lane*cos(rad),-lane*sin(rad)
        s=replace(s,game=t,x=obs.x+dx,z=obs.z+dz,heading=own,
                  vx=120.*sin(radians(own)),vz=120.*cos(radians(own)))
        n=f.step(s,obs)
        f.history.append(n)
        assert n.slot_error_m<1.e-6 and abs(n.separation_m-60.)<1.e-6
        assert not n.slot_age_s and n.slot_altitude_m==s.altitude
        assert n.maneuver=='FINAL'
    return f,s,obs


def run():
    for sign in (-1,1):
        route,s,o=bend(sign)
        nav=route.history
        assert max(-sign*n.turn_lead_dps for n in nav)>.1
        assert all(-.001<=-sign*n.turn_lead_dps<=3. for n in nav)
        assert all(n.turn_lead_dps==0. for n in nav if 4.<n.leader_time_s<6.)
        assert 90.<max(n.turn_trail_m for n in nav)<=150.
        assert not nav[-1].turn_trail_m and route.phase=='IN FORMATION'
        assert abs(nav[-1].commanded_kmh-432.)<.1
        assert max(abs(a.commanded_kmh-b.commanded_kmh) for a,b in zip(nav,nav[1:]))<=12.*3.6*.04+1e-6
        assert not any(n.turn_trail_m for n in bend(sign,outside=False)[0].history)
        assert not any(n.turn_trail_m or n.turn_lead_dps for n in bend(sign,fast=False)[0].history)
        route.turn_plan.trail=100.
        fresh=route.reacquire(s,[(0.,o)])
        assert fresh.turn_plan.last_speed is None and not fresh.turn_plan.trail
        route.select(Formation('trail',200))
        assert not route.turn_plan.trail and route.turn_plan.last_speed is None
        plan=TurnPlan()
        assert not plan.lead(.04,sign*8.,-sign*20.,0.)
        assert not plan.lead(.04,sign*8.,sign*20.,-sign*56.)
        # Traverse the former 55 degree threshold and roll back out.
        series=[]
        for a in (0,30,45,54,56,54,56,65,80,100,100,65,40,20,0):
            for _ in range(10):
                series.append(plan.pace(.04,170.,120.,sign*a,-700.))
        assert min(series)>=120.-1e-6 and max(series)<=170.
        assert max(abs(i-j) for i,j in zip(series,series[1:]))<=.480001
        assert min(series)<155.
    print('Passed Sport turn lead, outside setback, automatic return, slot metrics, speed blending and resets.')


if __name__=='__main__':run()
