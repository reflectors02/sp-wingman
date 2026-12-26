"""Regression for a joining F6F that sinks despite confirmed S inputs."""
from dataclasses import replace
from check import base
from hold import Hold

def run():
    for fast in (False,True):
        def setup(error,vy,rate=0.):
            s=replace(base,heading=0.,vz=100.,vy=vy)
            h=Hold(s)
            h.following=True
            h.fast=fast
            h.alt+=error
            h.slot_vy=h.preview_vy=rate
            return s,h
        s,h=setup(608.,-10.)
        k=h.update(s,0.)
        assert k.axis=='pitch' and k.direction==1 and h.climb_assist==1.
        if fast:assert h.request_vy>32. and k.seconds>.265
        else:assert 17.<h.request_vy<19. and .17<k.seconds<=.18001
        s,h=setup(20.,4.)
        h.update(s,0.)
        assert h.climb_assist==0.
        s,h=setup(110.,-8.,-40.)
        h.update(s,0.)
        assert h.climb_assist==0. and h.request_vy<0.
        # Close to the slot, keep ordinary braking for genuine overspeed.
        s,h=setup(55.,-11.)
        h.due['pitch']=1.
        h.accel=2.
        assert h.update(s,0.) is None
        h.spd-=12.
        k=h.update(s,.04)
        assert k.axis=='throttle' and k.direction==-1

        # Far below, avoid spacing cuts and restore missing power. Replay
        # representative SP2 states without pressing any real keys.
        for low,vy,v,cmd,power in [(588.,-10.,338.,321.,1.),
                                    (609.,3.9,329.,276.,.265),
                                    (690.,-18.,292.,259.,.074),
                                    (165.,-11.,360.,360.,.40)]:
            s,h=setup(low,vy)
            s=replace(s,vz=((v/3.6)**2-vy**2)**.5,throttle=power)
            h.spd=cmd/3.6
            h.due['pitch']=1.
            h.accel=2.
            k=h.update(s,0.)
            assert h.climb_power>.45
            if power==1.:assert k is None
            else:assert k and k.axis=='throttle' and k.direction==1
        s,h=setup(600.,-8.)
        h.spd=65.
        assert h.climb_throttle(s,13.,-15.)<0. and not h.climb_power
        h.spd=100.
        assert h.climb_throttle(s,-10.,-8.)==-8. and not h.climb_power
        h.slot_alt=s.altitude+15.
        assert h.climb_throttle(s,10.,-8.)==-8. and not h.climb_power
        h.slot_alt=s.altitude+600.
        h.following=False
        assert h.climb_throttle(s,12.,-8.)==-8. and not h.climb_power

        # Simulate a weak keyboard response at fixed game speed. Short S
        # taps barely balance the downward drift. Vary the response gain.
        for gain in (32.,42.,54.):
            s,h=setup(220.,-23.)
            axis=lift=end=sign=0.
            for i in range(4000):
                t=.005*i
                if i%8==0:
                    k=h.update(s,t)
                    if k and k.axis=='pitch':
                        end=t+k.seconds
                        sign=k.direction
                        # Extra time is allowed only for sustained rate
                        # shortfall with a positive correction.
                        if fast:assert k.direction*h.pitch_demand>0. and 0.<k.seconds<float('inf')
                        else:
                            if k.seconds>.18001:assert k.direction==1 and h.trim.extra>0.
                            assert k.seconds<=.26501
                goal=sign if t<end else 0.
                axis+=max(-.025,min(.025,goal-axis))
                lift+=(axis-lift)*.005/.23
                v=s.vy+.005*(gain*lift-3.-.04*s.vy)
                a=s.altitude+.005*v
                s=replace(s,game=s.game+.005,y=a,altitude=a,vy=v)
                if i==1999:assert v>0.,(gain,fast,v)
            assert a>base.altitude+40.,(gain,fast,a)
    print('Passed climbing rejoin, taper, moving slot and throttle checks in Classic and Sport.')
if __name__=='__main__':run()
