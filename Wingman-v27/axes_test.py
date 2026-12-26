"""Offline SP2 key scheduling and roll response checks. No OS input."""
from dataclasses import replace
from check import base
from hold import Hold


def catch_up(s):
    h=Hold(s)
    h.fast=h.following=True
    h.alt+=70.
    h.hdg=-25.
    h.spd=143.
    return h


def roll_test(gain,lag,sign):
    # Exercise both the fast simulation and the slower measured SP2 roll.
    # Prescribe the heading demand and model only the keyboard and bank.
    s=replace(base,heading=0.)
    h=Hold(s)
    h.following=h.fast=True
    h.hdg=sign*25.
    axis=end=direction=bank=rate=peak=0.
    lengths=[]
    for i in range(1200):
        t=i*.005
        if i%8==0:
            sample=replace(s,seq=i+1,game=s.game+t,bank=bank,roll_input=axis)
            for tap in h.commands(sample,t):
                if tap.axis!='roll':continue
                assert t>=end and abs(axis)<=.055
                lengths.append(tap.seconds)
                direction=tap.direction
                end=t+tap.seconds
        goal=direction if t<end else 0.
        axis+=max(-.025,min(.025,goal-axis))
        rate+=(gain*axis-rate)*.005/lag
        bank-=rate*.005
        peak=max(peak,abs(bank))
    assert abs(bank-h.request_bank)<3. and peak<abs(h.request_bank)+6.,(gain,sign,bank,peak)
    assert max(lengths[:2])<=.21001
    if gain<40.:
        assert .21001<max(lengths)<=.26501 and h.roll_response.gain<60.
    else:
        assert max(lengths)<=.21001


def run():
    s=replace(base,heading=0.,bank=-45.,vy=-10.,throttle=.78,vz=105.)
    axes={'roll','pitch','throttle'}
    for blocked in (set(),{'pitch'},{'roll'},{'throttle'},{'roll','pitch'},axes):
        h=catch_up(s)
        taps=h.commands(s,0.,iter(blocked))
        assert len(taps)==len(axes-blocked)
        assert {k.axis for k in taps}==axes-blocked
        assert all(k.direction==(-1 if k.axis=='roll' else 1) for k in taps)
        # A pending axis must remain available as soon as its block clears.
        assert {k.axis for k in h.commands(s,0.)}==blocked
        assert not h.commands(s,0.)
    moving=replace(s,roll_input=.08,pitch_input=-.08)
    assert [k.axis for k in catch_up(moving).commands(moving,0.)]==['throttle']
    single=catch_up(s)
    assert single.update(s,0.).axis=='roll' and single.update(s,.04) is None

    # Keep roll and pitch demands high throughout a low-power catch-up.
    # Feed back throttle only. Unanswered roll taps cannot justify longer keys.
    h=catch_up(s)
    power=s.throttle
    shifts=[]
    for i in range(100):
        t=i*.04
        sample=replace(s,seq=i+1,game=s.game+t,throttle=power)
        for tap in h.commands(sample,t):
            if tap.axis=='roll':
                assert tap.seconds<=.21001
            elif tap.axis=='throttle':
                assert tap.direction==1 and power<.99
                assert not shifts or t-shifts[-1]>=.379
                shifts.append(t)
                power=min(1.,power+tap.seconds*.22)
    assert power>=.99 and shifts[0]==0. and shifts[-1]<3.
    assert not h.roll_response.samples
    for sign in (-1,1):
        roll_test(28.,.10,sign)
        roll_test(163.,.1855,sign)
    print('Passed independent axis timing, catch-up throttle and fast/slow SP2 roll response.')


if __name__=='__main__':run()
