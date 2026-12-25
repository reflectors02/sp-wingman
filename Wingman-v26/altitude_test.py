"""Offline SimplePlanes 2 pitch tests. No OS input or plugin needed."""
from collections import deque
from dataclasses import replace
from math import cos, radians
from statistics import mean
from check import base
from hold import Hold
from altitude import PitchTrim


def follow(sink, bank, fast, gain, delay):
    # Approximate the two different pitch loads seen in the SP2 logs.
    # Hold horizontal speed and prescribe bank. The controller is free
    # to change vertical motion through simulated keyboard presses.
    s=replace(base,heading=0.,altitude=900.,y=900.,vz=110.,vy=-1.,throttle=.8)
    h=Hold(s)
    h.fast=fast
    h.following=True
    h.slot_vy=h.preview_vy=-1.
    y,vy=s.altitude,s.vy
    axis=end=direction=0.
    lag=deque([0.]*round(delay*200))
    errors=[]
    for i in range(16000):
        t=i*.005
        roll=bank*max(0.,min(1.,(t-24.)/4.,(62.-t)/4.))
        target=945.-t
        if i%8==0 and t>=end:
            sample=replace(s,seq=i+1,game=s.game+t,vy=vy,y=y,altitude=y,
                           bank=roll,pitch_input=-axis)
            h.alt=h.slot_alt=target
            h.hdg=-roll/(3.8 if fast else 3.6)
            tap=h.update(sample,t)
            if tap:
                end=t+tap.seconds+.006
                direction=tap.direction if tap.axis=='pitch' else 0.
                if tap.axis=='pitch':
                    assert tap.seconds<=(.26501 if direction>0 else .13501)
        goal=direction if t<end else 0.
        axis+=max(-.025,min(.025,goal-axis))
        lag.append(axis)
        vy+=.005*((9.81-sink+gain*lag.popleft())*cos(radians(roll))-9.81-.015*vy)
        y+=vy*.005
        errors.append(abs(target-y))
    return [mean(errors[a*200:b*200]) for a,b in ((15,24),(32,58),(67,80))]


def run():
    for sink in (1.48,5.93):
        for bank,fast in ((0.,False),(-40.,True),(40.,True)):
            errors=follow(sink,bank,fast,31.,.23)
            assert max(errors)<6.,(sink,bank,errors)
    for gain,delay in ((27.,.30),(38.,.18)):
        errors=follow(5.93,30.,True,gain,delay)
        assert max(errors)<10.,(gain,delay,errors)

    # Bank compensation must clear on rollout. A steep, deliberate
    # descent must remain available following an extended climb.
    trim=PitchTrim()
    for bank in (0.,45.):
        for _ in range(200):trim.update(.04,10.,-1.,bank,45.,True)
    assert 0.<trim.bias<=14. and 0.<trim.banked<=8.
    trim.update(.04,-34.,-2.,0.,-15.,True)
    assert trim.banked==trim.applied==trim.extra==0.
    s=replace(base,heading=0.,altitude=450.,y=450.,vy=-2.,vz=115.,bank=0.)
    h=Hold(s)
    h.fast=h.following=True
    h.trim=trim
    h.slot_vy=h.preview_vy=-34.
    h.alt=h.slot_alt=430.
    key=h.update(s,1.)
    assert key.axis=='pitch' and key.direction==-1 and key.seconds>.135 and h.request_vy< -34.

    # Recreate a late pullout with a low requested horizontal pace.
    # A sustained shortfall must let Shift through even during roll demand.
    s=replace(s,vy=-12.,bank=36.,throttle=0.)
    h=Hold(s)
    h.fast=h.following=True
    h.alt=h.slot_alt=680.
    h.slot_vy=h.preview_vy=28.
    h.hdg=-7.
    h.spd=74.
    for _ in range(25):h.trim.update(.04,32.,-12.,36.,230.,True)
    h.due['pitch']=2.
    key=h.update(s,1.)
    assert .5<h.climb_power<=.92 and key.axis=='throttle' and key.direction==1
    h.slot_alt=s.altitude
    assert h.climb_throttle(s,24.,-10.)<0. and h.climb_power==0.
    assert h.climb_throttle(s,-10.,-10.)<0. and h.climb_power==0.
    print('Passed adaptive altitude, sustained banks, rollout, response delays, dives and low-power recovery.')


if __name__=='__main__':run()
