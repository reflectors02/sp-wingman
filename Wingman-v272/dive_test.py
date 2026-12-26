"""Synthetic SimplePlanes 2 dives, using only offline motion and fake keys."""
from dataclasses import replace
from statistics import mean
from check import base
from follower import Follower,Observation
from formation import Formation
from hold import Hold,HELLCAT

def run():
    def command(height,vy,slot_vy,ahead,fast=True,following=True,err=-40.):
        s=replace(base,altitude=height,y=height,vz=115.,vy=vy,heading=0.)
        h=Hold(s)
        h.fast,h.following=fast,following
        h.alt+=err
        h.slot_vy,h.preview_vy=slot_vy,ahead
        tap=h.update(s,1.)
        return h.request_vy,tap
    down,w=command(650.,-22.,-46.,-43.)
    assert down< -45. and w.axis=='pitch' and w.direction==-1 and w.seconds>.135
    up,u=command(270.,-40.,-35.,50.,err=-200.)
    assert up>32. and u.axis=='pitch' and u.direction==1 and u.seconds>.18
    assert command(650.,-22.,-46.,-43.,fast=False)[0]==-11.
    assert command(650.,-22.,-46.,-43.,following=False)[0]==-9.
    near,recover=command(120.,-30.,-46.,-43.)
    assert down< -30.<near<=0. and recover.axis=='pitch' and recover.direction==1
    assert command(800.,0.,0.,0.,err=0.)==(0.,None)

    # The history already contains the next 150 m of the Trail route.
    # An abrupt dive starts at t=3 and reverses at t=13.
    def trajectory(fast,gain):
        s=replace(base,altitude=950.,y=950.,z=-150.,heading=0.,vz=100.)
        o=Observation(0.,0.,0.,950.,0.,100.)
        f=Follower.from_track(150,s,HELLCAT,[(0.,o)])
        h=Hold(s)
        f.fast=h.fast=fast
        h.following=True
        lift=axis=end=sign=0.
        errors=[]
        alts=[]
        for i in range(1,601):
            t=.04*i
            for j in range(8):
                goal=sign if t-.04+.005*j<end else 0.
                axis+=max(-.025,min(.025,goal-axis))
                lift+=(axis-lift)*.005/.23
                v=s.vy+.005*(gain*lift-1.41-.04*s.vy)
                a=s.altitude+v*.005
                s=replace(s,game=s.game+.005,z=s.z+.5,vy=v,y=a,altitude=a)
            y=950.-42.*min(10.,max(0.,t-3.))+30.*min(6.,max(0.,t-13.))
            n=f.step(s,o._replace(t=t,z=t*100.,altitude=y))
            f.history.append(n)
            h.alt=n.slot_altitude_m+f.height_offset
            h.slot_vy=n.slot_vy_mps
            h.preview_vy=n.preview_vy_mps
            h.hdg=n.steer_heading_deg
            h.spd=n.commanded_kmh/3.6
            tap=h.update(s,t)
            if tap and tap.axis=='pitch':
                sign=tap.direction
                end=t+tap.seconds
            if 4.5<=t<=14.5:errors.append(abs(s.altitude-h.alt))
            alts.append(s.altitude)
            if fast and i==100:
                assert n.slot_vy_mps==0. and n.preview_vy_mps< -35.
            if fast and i==350:
                assert n.slot_vy_mps< -35. and n.preview_vy_mps>24.
            if i==598:f.select(Formation('right',150))
            if fast and i==599:assert n.preview_vy_mps==n.slot_vy_mps==0.
        return mean(errors),min(alts),alts[-1]
    for gain in (32.,42.,54.):
        classic=trajectory(False,gain)
        sport=trajectory(True,gain)
        assert sport[0]<classic[0] and sport[1]>350. and sport[2]>sport[1]+30.,(classic,sport)
    print('Passed synthetic dives, early Trail pullout, low height taper, mode change, Classic and solo hold.')

if __name__=='__main__':run()
