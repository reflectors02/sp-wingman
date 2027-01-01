"""Offline regressions for fast Sport entries and the approach after rollout."""
from dataclasses import replace
from types import SimpleNamespace

from anticipation import Anticipation
from check_positions import frame
from check_rejoin import make_pair
from formation_core import Guidance
from servo import SportServo


def run():
    from formation import Formation
    from hold import Tap, RollResponse

    for side in (-1, 1):
        form = Formation('left' if side < 0 else 'right', 100)
        _, sample = make_pair(side, 'FINAL')
        sample = sample._replace(
            leader_course_deg=(-side*8.) % 360., leader_kmh=375., slot_altitude_m=900.,
            commanded_kmh=362., lateral_error_m=0., along_error_m=-50.,
            observed_turn_dps=-10.*side, slot_turn_dps=-10.*side,
            requested_right_m=form.offset, requested_aft_m=0, lift_m=0)
        plane = replace(frame(), bank=40.*side, throttle=1.)
        intent = Guidance(0., -side*62., 20., 110., 0., -side*13., -side*10.,
                          -50., 0., 0., 1.)

        def play(s=plane, n=sample, g=intent, position=form, auto=True):
            a = Anticipation()
            for i in range(26):
                time = .04*i
                aircraft = replace(s, game=time)
                nav = n._replace(observed_turn_dps=n.observed_turn_dps*time)
                guide = replace(g, time=time)
                bank = a.entry_bank
                out, demand = a.apply(aircraft, nav, guide, position, auto)
                assert out._replace(commanded_kmh=nav.commanded_kmh) == nav
                if not a.pressure:
                    assert replace(demand, bank=g.bank) == guide
                assert 0. <= a.entry_bank <= min(16., bank+15.*.04+.0001)
                assert 0. <= a.entry_lift <= 1. and 0. <= a.reserve <= 6.
            return a, out, demand

        a, out, demand = play()
        assert a.entry_frames and a.entry_bank > 0. and a.entry_lift > 0.
        assert -side*intent.bank < -side*demand.bank <= 74.
        assert not a.reserve and out == sample
        assert not play(s=replace(plane, vy=20.))[0].entry_lift
        assert not play(s=replace(plane, bank=side*56.))[0].entry_lift
        assert not play(g=replace(intent, bank=-side*79.))[0].entry_bank
        for kwargs in [dict(auto=False), dict(position=Formation('trail', 100)),
                       dict(position=Formation.custom(side*100, 60)),
                       dict(g=replace(intent, forecast=side*5.)),
                       dict(s=replace(plane, bank=-side*28.)),
                       dict(s=replace(plane, bank=175.))]:
            test, _, _ = play(**kwargs)
            assert not test.entry_frames and not test.reserve_frames
        for updates in [dict(response='Classic'), dict(maneuver='DROP BACK'),
                        dict(maneuver='ALIGN'), dict(slot_age_s=.25),
                        dict(leader_kmh=275.), dict(capture_correction_kmh=3.),
                        dict(capture_correction_kmh=-3.), dict(along_error_m=24.),
                        dict(lateral_error_m=-50.*side), dict(slot_turn_dps=2.*side),
                        dict(observed_turn_dps=5.*side)]:
            test, _, _ = play(s=replace(plane, throttle=.6), n=sample._replace(**updates))
            assert not test.entry_frames and not test.reserve_frames, updates

        partial = replace(plane, throttle=.5)
        test, out, _ = play(s=partial)
        assert test.reserve > 0. and out.commanded_kmh > sample.commanded_kmh
        straight = sample._replace(observed_turn_dps=0., slot_turn_dps=0.)
        low = replace(partial, altitude=880., bank=0.)
        climb = replace(intent, climb=8., turn=0., bank=0., forecast=0.)
        assert play(low, straight, climb)[0].reserve > 0.
        assert not play(low, straight._replace(capture_correction_kmh=2.), climb)[0].reserve
        assert not play(low, straight, replace(climb, climb=-3.))[0].reserve

        # Go from a turn to a straight rejoin. A new turn, control
        # handback, time jump or new position cancels the trim assist.
        aligned = replace(plane, game=1.04, bank=-side*3.)
        level = replace(climb, time=aligned.game, climb=0.)
        a.apply(aligned, straight, level, form, True)
        assert a.settle == 1. and not a.entry_bank and not a.entry_lift

        def trim(assist, aircraft=aligned, blocked=()):
            h = SimpleNamespace(request_bank=0., roll_rate=0., roll_response=RollResponse(),
                turn_route=SimpleNamespace(assist=assist), coord=SimpleNamespace(), due={})
            taps = []
            SportServo().roll(h, aircraft, 1., level, {'roll': 0.}, blocked, taps, Tap)
            return taps

        assert not trim(a, blocked=('roll',))
        normal, reduced = trim(None)[0], trim(a)[0]
        assert normal.direction == reduced.direction and .042 <= reduced.seconds < normal.seconds
        assert trim(a, replace(aligned, game=1.08)) == [normal]
        assert trim(a, replace(aligned, bank=12.)) == trim(None, replace(aligned, bank=12.))

        def lift(assist, guide=level, blocked=()):
            h = SimpleNamespace(turn_route=SimpleNamespace(assist=assist), filtered_vy=0.,
                                coord=SimpleNamespace(), due={})
            taps = []
            SportServo().lift(h, aligned, 1., guide, {'pitch': 0.}, blocked, taps, Tap)
            return taps, h.due

        assert not lift(a, blocked=('pitch',))[0]
        base, due = lift(None)
        light, next_due = lift(a)
        assert base[0].direction == light[0].direction == 1
        assert .045 <= light[0].seconds < base[0].seconds
        assert 1.+light[0].seconds+.20 <= next_due['pitch'] < due['pitch']
        urgent = replace(level, climb=12.)
        assert lift(a, urgent) == lift(None, urgent)

        # A fast approach can augment an existing cut but never command
        # less than leader pace or brake an aircraft that is falling back.
        full = replace(aligned, vz=118., game=1.08)
        capture = straight._replace(leader_course_deg=0., capture_correction_kmh=10.,
                                    commanded_kmh=402.)
        out, _ = a.apply(full, capture, replace(level, time=1.08), form, True)
        assert 0. < a.capture <= 4. and not a.reserve
        assert capture.leader_kmh <= out.commanded_kmh < capture.commanded_kmh
        for speed, change in [(118., 0.), (100., 10.)]:
            a = play()[0]
            a.apply(replace(full, vz=speed), capture._replace(capture_correction_kmh=change),
                    replace(level, time=1.08), form, True)
            assert not a.capture
        for time, position, auto, nav in [
                (1.08, form, False, straight), (1.4, form, True, straight),
                (1.08, replace(form, lift_m=35), True, straight),
                (1.08, form, True, straight._replace(observed_turn_dps=side*6.))]:
            a = play()[0]
            a.apply(replace(aligned, game=time), nav, replace(level, time=time), position, auto)
            assert not (a.entry_bank or a.entry_lift or a.reserve or a.settle)
    print('Passed mirrored fast turns, recovery trim, speed reserve, clearance and handback checks.')
