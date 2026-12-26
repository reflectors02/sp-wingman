"""SP2 Sport mode tests. No game, plugin or keyboard output required."""
from dataclasses import replace
import math
from check import base
from hold import Hold,discontinuity

def exercise(bank,vy,alt_error,leader_vy=0.,fast=True):
    s=replace(base,bank=bank,heading=0.,vy=vy,vz=95.)
    h=Hold(s)
    h.following=True
    h.fast=fast
    h.hdg=-36. if bank>0 else 36.
    h.alt+=alt_error
    h.slot_vy=leader_vy
    return h,h.update(s,1.)

def run():
    for side in (-1,1):
        h,tap=exercise(58.*side,-8.,16.)
        assert tap.axis=='pitch' and tap.direction==1 and .14<tap.seconds<=.18001
        assert 45.<abs(h.request_bank)<59. and h.support>.8
        h,tap=exercise(58.*side,-23.,55.)
        assert h.recovering_height and abs(h.request_bank)<=40 and tap.axis=='pitch'
        h,tap=exercise(58.*side,-12.,-26.,-32.)
        assert not h.recovering_height and -46.<h.request_vy< -32. and h.support==0
        h,tap=exercise(58.*side,-23.,55.,fast=False)
        assert abs(h.request_bank)==30 and not h.recovering_height and h.support==0
    assert discontinuity(base,replace(base,seq=base.seq+1,game=base.game+.04,z=4.,vz=base.vz-22.84)).startswith('Speed jump')
    # Simplified sensitivity test for the one-axis key scheduler.
    # Both bank and virtual pitch input now affect vertical game motion.
    for gain in (32.,42.,54.):
        losses=[]
        for fast in (False,True):
            s=replace(base,bank=59.,heading=0.,vy=-9.,vz=95.)
            h=Hold(s)
            h.fast=fast
            h.following=True
            h.hdg=-36.
            h.alt+=18.
            axis=lift=0.
            expires=0.
            for i in range(2000):
                t=i*.005
                if i%8==0:
                    tap=h.update(s,t)
                    if tap and tap.axis=='pitch':
                        expires=t+tap.seconds
                        sign=tap.direction
                goal=sign if t<expires else 0.
                axis+=max(-.025,min(.025,goal-axis))
                lift+=(axis-lift)*.005/.23
                # Isolate pitch in a held bank, with fixed game speed.
                vy=s.vy+.005*((8.4+gain*lift)*math.cos(math.radians(s.bank))-9.81-.04*s.vy)
                s=replace(s,game=s.game+.005,vy=vy,altitude=s.altitude+vy*.005)
            losses.append(base.altitude-s.altitude)
        assert abs(losses[1])<abs(losses[0]),losses
    print('Passed held-bank simulation, both directions, assisted pull, leader descent, Classic and speed discontinuity.')
