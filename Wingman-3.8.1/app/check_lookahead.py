"""Exercise the 3.8.1 Sport corrections without a game, network or keyboard."""
from dataclasses import replace
from math import isclose
from types import SimpleNamespace

from anticipation import Anticipation
from check_positions import frame
from check_rejoin import make_pair
from formation_core import Guidance


def run():
    from formation import Formation
    from hold import Tap

    for side in (-1, 1):
        form = Formation('left' if side < 0 else 'right', 100)
        _, example = make_pair(side, 'FINAL')
        nav = example._replace(leader_kmh=360., commanded_kmh=369.,
            along_error_m=-25., lateral_error_m=0., requested_right_m=side*100,
            requested_aft_m=0, lift_m=0, slot_altitude_m=900.,
            observed_turn_dps=0., slot_turn_dps=0.)
        guide = Guidance(0., side*23., 12., 100., 0., side*4., side*3., -25., 0., 0., 1.)
        plane = replace(frame(), bank=-40.*side)

        def test(base=nav, aircraft=plane, *, closing=0., outside=0., sinking=0.,
                 automatic=True, position=form, stale=False, intent=guide, ticks=26):
            a = Anticipation()
            for i in range(ticks):
                time = i*.04
                s = replace(aircraft, seq=i, game=time)
                n = base._replace(lateral_error_m=base.lateral_error_m-side*closing*time,
                    observed_turn_dps=base.observed_turn_dps-outside*side*time,
                    slot_vy_mps=base.slot_vy_mps+sinking*time,
                    preview_vy_mps=base.slot_vy_mps+sinking*time)
                g = replace(intent, time=time+float(stale)) if intent else None
                out, demand = a.apply(s,n,g,position,automatic)
                # No feature may silently change the requested geometry or
                # the join stage. Assisted speed and preview are separate.
                assert out._replace(commanded_kmh=n.commanded_kmh,
                                    preview_vy_mps=n.preview_vy_mps)==n
                if demand:
                    assert demand.weight==g.weight and demand.time==g.time
                    assert isclose(demand.above,g.above)
            return a, s, n, g, out, demand

        a, s, n, g, out, demand = test(closing=24.)
        assert a.pressure>0. and a.projected<50. and a.cross_frames
        assert 0.<(demand.bank-g.bank)*side<=30. and 0.<(demand.turn-g.turn)*side<=9.
        assert not a.pullout and not a.boost
        assert not test(closing=-10.)[0].pressure
        assert not test(closing=22., ticks=7)[0].pressure
        assert not test(closing=24., stale=True)[0].pressure
        assert not test(closing=24., intent=None)[0].pressure
        assert not test(closing=24., position=Formation.custom(10,80))[0].pressure
        for bad in (n._replace(response='Classic'), n._replace(slot_age_s=1.),
                    n._replace(leader_kmh=65.), n._replace(maneuver='PASS')):
            assert not test(bad, closing=18.)[0].samples
        for option in (dict(automatic=False),dict(position=Formation('trail',100)),
                       dict(aircraft=replace(s,bank=176.7)),dict(aircraft=replace(s,vy=float('nan')))):
            assert not test(closing=22., **option)[0].samples
        # Stale and reversed time must invalidate the estimate immediately.
        for time in (1.4, .9, .9):
            a.apply(replace(s,game=time),n,replace(g,time=time),form,True)
            assert not a.pressure and len(a.samples)==1 and a.projected is None
        changed = Formation(form.mode,form.spacing,lift_m=40)
        a.apply(replace(s,game=.94),n,replace(g,time=.94),changed,True)
        assert len(a.samples)==1 and not a.pressure
        # Only an opening, outside arc with available throttle may gain power.
        outside = replace(plane,bank=side*30.)
        a,s,n,g,out,demand=test(aircraft=outside, outside=5.)
        assert a.power_frames>0 and 0.<out.commanded_kmh-n.commanded_kmh<=14.40001
        assert not a.pullout and not a.pressure and g==demand
        assert not test(aircraft=outside,outside=-5.)[0].boost
        assert not test(aircraft=replace(outside,throttle=1.),outside=5.)[0].boost
        for updates in (dict(capture_correction_kmh=4.),dict(capture_correction_kmh=-4.),
                        dict(along_error_m=12.),dict(slot_vy_mps=-10.),dict(maneuver='ALIGN'),
                        dict(slot_turn_dps=side*4.)):
            assert not test(nav._replace(**updates),outside,outside=5.)[0].boost
        # Only lighten the slowdown for a very wide inside station. Aft
        # contributes to the arc speed, even with the same lateral offset.
        wide = Formation.custom(260*side, 100)
        slow = replace(plane, throttle=.2, vz=86.)
        arc = nav._replace(observed_turn_dps=3.*side, slot_turn_dps=3.*side,
            requested_right_m=wide.offset, requested_aft_m=wide.aft,
            formation='custom', spacing_m=wide.spacing, along_error_m=70.,
            commanded_kmh=3.6*76.)
        a,s,n,g,out,demand=test(arc,slow,position=wide)
        assert 0. < a.inside <= 12. and a.inside_frames and g==demand
        assert n.commanded_kmh < out.commanded_kmh < 3.6*87.
        assert not a.boost and not a.pressure and not a.pullout
        preset = Formation(form.mode,260)
        assert 0.<test(arc,slow,position=preset)[0].inside<a.inside
        assert not test(arc,slow,position=form)[0].inside
        for updates in (dict(capture_correction_kmh=3.),dict(maneuver='ALIGN'),
                        dict(along_error_m=-5.),dict(slot_turn_dps=-2.*side),
                        dict(commanded_kmh=330.),dict(slot_vy_mps=10.),
                        dict(lateral_error_m=90.),dict(observed_turn_dps=8.*side)):
            assert not test(arc._replace(**updates),slow,position=wide)[0].inside
        for changes in (dict(throttle=1.),dict(vz=100.),dict(bank=80.),dict(altitude=941.)):
            assert not test(arc,replace(slow,**changes),position=wide)[0].inside
        # A diving wingman sees the banked leader begin to level. The signed
        # goal and its real vertical speed remain untouched.
        dive = nav._replace(observed_turn_dps=side*7.,slot_vy_mps=-24.)
        aircraft = replace(plane,vy=-26.)
        a,s,n,g,out,demand=test(dive,aircraft,sinking=14.)
        assert 0.<a.pullout<=9. and a.exit_frames>0
        assert out.preview_vy_mps>n.preview_vy_mps and demand.climb>g.climb
        assert not test(dive,aircraft,sinking=-12.)[0].pullout
        assert not test(dive,replace(aircraft,bank=0.),sinking=14.)[0].pullout
        assert not test(dive,replace(aircraft,altitude=950.),sinking=14.)[0].pullout
        assert test(dive._replace(maneuver='ALIGN'),aircraft,sinking=14.,intent=None)[0].pullout
        h = SimpleNamespace(fast=True,following=True,link_hold=False,track_span=.4,
            slot_alt=900.,alt=900.,vertical=SimpleNamespace(recovery=0.),
            request_vy=-8.,filtered_vy=-26.,due={'pitch':1.})
        original=Tap('pitch',1,.12)
        for taps in ([],[Tap('roll',1,.1)],[Tap('pitch',-1,.12)],[Tap('pitch',1,.8)]):
            copy=list(taps)
            a.support_exit(h,s,1.,taps,Tap)
            assert taps==copy
        for k,value in (('fast',False),('following',False),('link_hold',True),
                        ('track_span',.01),('alt',930.),('request_vy',-25.)):
            old=getattr(h,k)
            setattr(h,k,value)
            taps=[original]
            a.support_exit(h,s,1.,taps,Tap)
            assert taps==[original]
            setattr(h,k,old)
        taps=[original]
        a.support_exit(h,replace(s,game=s.game+.04),1.,taps,Tap)
        assert taps==[original]
        a.support_exit(h,s,1.,taps,Tap)
        assert .12<taps[0].seconds<=.461 and h.due['pitch']>=1.+taps[0].seconds
        a.reset()
        assert a.frame is None and not a.pressure and not a.pullout and not a.boost
    print('Passed Sport crossing, outside power, inside speed, pullout, symmetry, resets and input priority.')
