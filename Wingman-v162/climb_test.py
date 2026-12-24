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
        assert k.axis=='pitch' and k.direction==1 and .17<k.seconds<=.18001
        assert 17.<h.request_vy<19. and h.climb_assist==1.
        s,h=setup(20.,4.)
        h.update(s,0.)
        assert h.climb_assist==0.
        s,h=setup(110.,-8.,-40.)
        h.update(s,0.)
        assert h.climb_assist==0. and h.request_vy<0.
        s,h=setup(165.,-11.)
        h.due['pitch']=1.
        h.accel=2.
        assert h.update(s,0.) is None
        h.spd-=12.
        k=h.update(s,.04)
        assert k.axis=='throttle' and k.direction==-1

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
                        assert k.seconds<=.18001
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
