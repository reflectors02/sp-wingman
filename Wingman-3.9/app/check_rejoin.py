"""Regression checks on synthetic SimplePlanes frames. No live game inputs."""
from dataclasses import replace
from math import cos, isclose, radians, sin
from types import SimpleNamespace

from rejoin_turns import Rejoin, wrap


def make_pair(sign, maneuver):
    from hold import Frame
    from follower import Sample

    aligning = maneuver == 'ALIGN'
    heading = sign * (14. if aligning else -5.)
    speed = 90. if aligning else 97.
    frame = Frame(1, 10., 0., 800., -100., speed*sin(radians(heading)), 0.,
                  speed*cos(radians(heading)), 800., 0., (15. if aligning else -46.)*sign,
                  heading % 360., .6, 0., 0., 0.)
    sample = Sample(**dict.fromkeys(Sample._fields, 0.))._replace(
        formation='right' if sign > 0 else 'left', spacing_m=100,
        response='Sport', maneuver=maneuver, leader_kmh=93.*3.6,
        slot_altitude_m=800., lateral_error_m=sign*(-65. if aligning else -100.3),
        along_error_m=-245. if aligning else -102.,
        observed_turn_dps=sign*(-10. if aligning else -1.4),
        slot_turn_dps=sign*(-.2 if aligning else 0.),
        steer_heading_deg=(sign*(9. if aligning else -7.)) % 360.)
    return frame, sample


def check_drop(sign):
    s, nav = make_pair(sign, 'DROP BACK')
    prior = nav._replace(maneuver='FINAL', lateral_error_m=-99.9*sign,
                         steer_heading_deg=(4.*sign) % 360.)
    h = Rejoin()
    assert h.apply(s, prior) is prior
    for i in range(18):
        frame = replace(s, game=s.game+.04*(i+1))
        result = h.apply(frame, nav)
        assert result._replace(steer_heading_deg=nav.steer_heading_deg) == nav
        delta = sign * wrap(result.steer_heading_deg - nav.steer_heading_deg)
        if i == 0:
            assert isclose(delta, 2.)
        assert sign * wrap(result.steer_heading_deg - frame.heading) <= 1e-8
        if i:
            assert 0. <= delta <= last + 1e-8
        last = delta
    assert result is nav and h.entered is None
    # A deliberate side change, old sample or closing too fast must not blend.
    for old, now, frame, dt, automatic in (
        (prior._replace(formation='trail'), nav, s, .04, True),
        (prior._replace(spacing_m=120), nav, s, .04, True),
        (prior._replace(maneuver='ALIGN'), nav, s, .04, True),
        (prior, nav, s, .22, True),
        (prior, nav, s, .04, False),
        (prior, nav, replace(s, vz=110.), .04, True),
        (prior, nav, replace(s, bank=sign*35.), .04, True),
        (prior, nav._replace(along_error_m=-40.), s, .04, True),
        (prior, nav._replace(observed_turn_dps=6.), s, .04, True),
    ):
        h.reset()
        h.apply(s, old)
        assert h.apply(replace(frame, game=s.game+dt), now, automatic=automatic) is now
        assert not h.heading_delta and not h.rate_delta


def check_drift(sign):
    # The wingman is already safely behind and moving farther out. Stop
    # leading the rollout immediately if the leader slows or turns again.
    s, nav = make_pair(sign, 'DROP BACK')
    s = replace(s, vx=-sign*11., vz=85., bank=sign*2.)
    nav = nav._replace(lateral_error_m=-sign*208., observed_turn_dps=0.,
                       steer_heading_deg=(-sign*2.) % 360.)
    aft_side = -115.*sign
    for retreat, changes, speed, planned in (
        (aft_side, {}, 85., False),
        (aft_side, {}, 85., True),
        (-aft_side, {}, 85., False),
        (aft_side, dict(along_error_m=-68.), 85., False),
        (aft_side, dict(observed_turn_dps=-sign*5.), 85., False),
        (aft_side, dict(lateral_error_m=-sign*165.), 85., False),
        (aft_side, {}, 97., False),
    ):
        h = Rejoin()
        h.apply(s, nav._replace(maneuver='ALIGN' if planned else 'FINAL'))
        h.apply(replace(s, game=10.04), nav)
        now = nav._replace(**changes)
        r = h.apply(replace(s, game=10.08, vz=speed), now, retreat_side=retreat)
        assert r._replace(steer_heading_deg=now.steer_heading_deg) == now
        if not changes and speed == 85. and retreat == aft_side and not planned:
            assert 0. < sign*h.heading_delta <= 6.
            assert sign * wrap(r.steer_heading_deg - now.steer_heading_deg) > 0.
            assert h.apply(replace(s, game=10.12, vx=sign*6.), now,
                           retreat_side=retreat) is now
        else:
            assert r is now and h.heading_delta == 0.


def check_align(sign):
    s, nav = make_pair(sign, 'ALIGN')
    h = Rejoin()
    assert h.apply(s, nav) is nav
    previous = 0.
    for i in range(1, 31):
        frame = replace(s, game=s.game+.04*i)
        result = h.apply(frame, nav)
        assert result._replace(slot_turn_dps=nav.slot_turn_dps) == nav
        delta = -sign*(result.slot_turn_dps - nav.slot_turn_dps)
        assert 0. < delta <= Rejoin.LEAD_LIMIT + 1e-8
        assert previous <= delta <= previous + Rejoin.LEAD_SLEW*.04 + 1e-8
        assert abs(result.slot_turn_dps) <= abs(nav.observed_turn_dps)
        previous = delta
    assert isclose(delta, Rejoin.LEAD_LIMIT)
    # A reversal cancels immediately. Never amplify an inside turn or a cue
    # the planner has already anticipated.
    for changes in (
        dict(observed_turn_dps=sign*9.), dict(slot_turn_dps=sign*4.),
        dict(slot_turn_dps=-sign*10.), dict(steer_heading_deg=sign*20.),
        dict(along_error_m=-90.), dict(slot_altitude_m=875.),
        dict(formation='trail'), dict(formation='custom'), dict(response='Classic'),
        dict(maneuver='FINAL'), dict(slot_age_s=1.), dict(observed_turn_dps=0.),
        dict(leader_course_deg=sign*14.), dict(leader_kmh=40.),
    ):
        h.reset()
        h.apply(replace(s, game=s.game+.04), nav)
        h.apply(replace(s, game=s.game+.08), nav)
        assert h.rate_delta
        other = nav._replace(**changes)
        assert h.apply(replace(s, game=s.game+.12), other) is other
        assert h.rate_delta == 0. and h.heading_delta == 0.
    for bad in (replace(s, bank=sign*75.), replace(s, game=11.), replace(s, vz=155.),
                replace(s, heading=float('nan')), replace(s, bank=-sign*25.)):
        h.reset()
        h.apply(replace(s, game=9.96), nav)
        assert h.apply(bad, nav) is nav
    h.reset()
    h.apply(s, nav)
    assert h.apply(replace(s, game=10.04), nav, automatic=False) is nav
    assert h.apply(replace(s, game=10.08), nav) is nav


def check_rollout(sign):
    s, nav = make_pair(sign, 'ALIGN')
    leaving = nav._replace(observed_turn_dps=-sign*3., slot_turn_dps=-sign*13.,
                           steer_heading_deg=(sign*12.) % 360.)
    banked = replace(s, game=10.08, bank=68.*sign)
    fast = -sign*16.

    def primed():
        h = Rejoin()
        h.apply(s, nav)
        assert h.apply(replace(s, game=10.04), nav) is not nav
        return h

    h = primed()
    result = h.apply(banked, leaving, local_rate=fast)
    assert result._replace(slot_turn_dps=leaving.slot_turn_dps) == leaving
    assert 0. < sign*h.rate_delta <= 7.
    assert 3. < -sign*result.slot_turn_dps < 13.
    # A smaller bend cannot be over-trimmed, even with rapid rotation.
    milder = leaving._replace(slot_turn_dps=-sign*6.)
    r = h.apply(replace(banked, game=10.12), milder, local_rate=fast)
    assert 5. <= -sign*r.slot_turn_dps < 6.
    for frame, rate, changes in (
        (banked, -sign*6., {}), (banked, -fast, {}),
        (banked, fast, dict(along_error_m=-90.)),
        (banked, fast, dict(slot_age_s=1.)),
        (banked, fast, dict(leader_course_deg=sign*20.)),
        (banked, fast, dict(observed_turn_dps=-sign*12.)),
        (banked, fast, dict(slot_turn_dps=sign*8.)),
        (replace(banked, game=10.4), fast, {}),
        (replace(banked, bank=sign*25.), fast, {}),
    ):
        h = primed()
        other = leaving._replace(**changes)
        assert h.apply(frame, other, local_rate=rate) is other
        assert not h.rate_delta
    # While a reversal travels down the delayed path the only adjustment
    # allowed is to reduce the stale cue, without steering into the new turn.
    h = primed()
    reversing = leaving._replace(observed_turn_dps=sign*4.)
    easing = h.apply(banked, reversing, local_rate=fast)
    assert 0. < -sign*easing.slot_turn_dps < -sign*reversing.slot_turn_dps
    assert easing._replace(slot_turn_dps=reversing.slot_turn_dps) == reversing
    # Never trim a turn that had no preview, or reuse a preview after the
    # old cue clears, a control handoff or a long stretch on a steady bend.
    h = Rejoin()
    h.apply(s, leaving)
    assert h.apply(banked, leaving, local_rate=fast) is leaving
    for manual in (False, True):
        h = primed()
        other = leaving if manual else reversing._replace(slot_turn_dps=-sign*2.)
        assert h.apply(banked, other, local_rate=fast, automatic=not manual) is other
        assert h.preview_time is None
        assert h.apply(replace(banked, game=10.12), leaving, local_rate=fast) is leaving
    h = primed()
    steady = leaving._replace(observed_turn_dps=leaving.slot_turn_dps)
    for i in range(1, 53):
        assert h.apply(replace(banked, game=10.04+.1*i), steady, local_rate=fast) is steady
    assert h.apply(replace(banked, game=15.34), leaving, local_rate=fast) is leaving
    assert h.preview_time is None


def check_crossing(pilot, sign):
    """A shallow, unplanned crossing must retain the planner's retreat side."""
    from hold import HELLCAT
    from follower import Observation
    from formation import Formation
    s, _ = make_pair(sign, 'DROP BACK')
    s = replace(s, x=1.1*sign, z=-103., game=0.)
    leader = Observation(0., 0., 0., 800., 0., 93., 0.)
    route = pilot.Follower.from_track(200., s, HELLCAT, [(0., leader)])
    route.select(Formation('right' if sign > 0 else 'left', 100))
    route.join.stage = 'FINAL'
    h = pilot.Hold(s)
    h.fast = h.following = route.fast = True
    h.turn_route = route
    for i in range(1, 22):
        t = .04*i
        frame = replace(s, game=t, seq=i+1, x=s.x+s.vx*t, z=s.z+s.vz*t)
        n = route.step(frame, leader._replace(t=t, z=93.*t))
        route.history.append(n)
        h.alt = h.slot_alt = n.slot_altitude_m
        h.spd = n.commanded_kmh/3.6
        h.hdg, h.turn_rate, h.mac_rate = n.steer_heading_deg, n.slot_turn_dps, n.observed_turn_dps
        h.slot_course_deg = n.slot_course_deg if n.maneuver == 'FINAL' else None
        assert not h.commands(frame, t, {'roll', 'pitch', 'throttle'})
        if i < 4:
            assert n.maneuver == 'FINAL' and sign*h.request_bank < -20.
        else:
            assert n.maneuver == 'DROP BACK' and sign*route.join.side < 0.
            assert not h.servo.active and route.guidance is None
            if i == 4:
                assert abs(h.request_bank) < 1e-6 and sign*route.rejoin.heading_delta > 0.
    assert not route.rejoin.heading_delta and sign*h.request_bank > 10.


def check_installed(pilot, sign):
    """Real planner and hold with the leader turning while the aft point is straight."""
    from hold import HELLCAT
    from follower import Observation, Follower
    from formation import Formation
    import tight
    s, _ = make_pair(sign, 'ALIGN')
    s = replace(s, x=15.*sign, z=-235., game=0.)
    leader = Observation(0., 0., 0., 800., 0., 95., 0.)
    forms = Formation('right' if sign > 0 else 'left', 100)
    base = tight.PrecisionFollower(Follower, precision=False)
    a, b = [cls.from_track(200., s, HELLCAT, [(0., leader)]) for cls in (base, pilot.Follower)]
    holds = [pilot.Hold(s), pilot.Hold(s)]
    for route, hold in zip((a, b), holds):
        route.select(forms)
        route.fast = hold.fast = hold.following = True
        hold.turn_route = route
    advances = []
    for i in range(1, 34):
        t = .04*i
        course = -sign * 10. * max(0., t-.32)
        leader = leader._replace(t=t, course=course % 360.,
            x=leader.x+3.8*sin(radians(course)), z=leader.z+3.8*cos(radians(course)))
        frame = replace(s, seq=i+1, game=t, x=s.x+s.vx*t, z=s.z+s.vz*t)
        stock, revised = [r.step(frame, leader) for r in (a, b)]
        assert stock.maneuver == revised.maneuver == 'ALIGN'
        assert stock == revised._replace(slot_turn_dps=stock.slot_turn_dps)
        assert b.guidance is None and b.outside is None
        for obj, h, n in zip((a, b), holds, (stock, revised)):
            obj.history.append(n)
            h.alt = h.slot_alt = n.slot_altitude_m
            h.hdg, h.turn_rate, h.mac_rate = n.steer_heading_deg, n.slot_turn_dps, n.observed_turn_dps
            h.spd = n.commanded_kmh/3.6
            assert not h.commands(frame, t, {'roll', 'pitch', 'throttle'})
            assert not h.servo.active and h.slot_course_deg is None
        advances.append(sign * (holds[1].request_bank - holds[0].request_bank))
    assert max(advances) > 8. and min(advances) >= -1e-8
    assert b.rejoin.align_frames > 0 and b.rejoin.rate_delta * sign < 0.
    assert any('ALIGN preview' in line for line in b.summary())
    fresh = b.reacquire(frame, [(0., leader)], same_leader=True)
    assert fresh.rejoin is not b.rejoin and fresh.rejoin.previous is None
    assert fresh.rejoin.align_frames == b.rejoin.align_frames
    assert not fresh.rejoin.rate_delta and not fresh.rejoin.entered
    # Verify that the actual input archive records only current-frame cues.
    session = pilot.Session(SimpleNamespace(), pilot.profile()[0], True)
    session.hold, session.route = holds[1], b
    from hold import Tap
    tap = Tap('roll', -sign, .10)
    for age in (0., .04):
        match = SimpleNamespace(frame=replace(frame, game=t+age), probe_seq=frame.seq, skew=0.)
        session.begin_tap(match, tap, 'KeyA' if sign > 0 else 'KeyD', t+age)
        event = session.responses[-1]
        assert not event['precision_active'] and not event['forecast_dps']
        if not age:
            assert event['align_preview_dps'] * sign < 0.
        else:
            assert event['align_preview_dps'] == event['drop_blend_deg'] == ''


def run(pilot):
    for sign in (1, -1):
        check_drop(sign)
        check_drift(sign)
        check_align(sign)
        check_rollout(sign)
        check_crossing(pilot, sign)
        check_installed(pilot, sign)
    print('Passed Sport rejoin on both sides, handoff, preview, rollout, separation gates, resets and logging.')
