"""Offline checks for the 3.8.1 editor, requested positions and rejoin geometry."""
from dataclasses import replace
from math import cos, hypot, isclose, radians, sin
from types import SimpleNamespace

from rejoin_turns import Rejoin


def close(a, b):
    assert isclose(a, b, abs_tol=1e-7), (a, b)


def invalid(fn, *args):
    try:
        fn(*args)
    except (ValueError, KeyError, TypeError):
        return
    raise AssertionError(f'Invalid input accepted: {args!r}')


def frame(right=0., forward=0., height=0., *, course=0., speed=100., game=0.):
    from hold import Frame
    a = radians(course)
    x = right*cos(a) + forward*sin(a)
    z = forward*cos(a) - right*sin(a)
    return Frame(round(game*25.), game, x, 900.+height, z, speed*sin(a), 0.,
                 speed*cos(a), 900.+height, 0., 0., course, .65, 0., 0., 0.)


def geometry(pilot):
    from formation import Formation
    from follower import Observation
    from hold import HELLCAT
    for bad in [(0, 0), (59, 0), (57, -18), (180, 241), (301, 0), (120.1, 0),
                (True, 120), (120, False), (100, 0, False), (100, 0, 201), (0, 60, -201),
                (None, 100), (100, 0, float('nan')), (100, float('inf'))]:
        invalid(Formation.custom, *bad)
    for bad in [('left', 70.0), ('trail', 61), ('right', 310),
                ('custom', 100, 100, 20), ('left', 100, 1, 0), ('other', 100)]:
        invalid(Formation, *bad)
    for x, y in [(36, -48), (0, 60), (0, -60), (180, 240), (-300, 0)]:
        close(Formation.custom(x, y).spacing, hypot(x, y))
    for fast in (False, True):
        for course in (0., 90., 175., 270., 359.99):
            for right, aft, lift in [(113, 87, 29), (-113, -87, -29),
                                     (0, -120, 200), (0, 120, -200),
                                     (60, 0, 0), (30, 52, 35)]:
                leader = Observation(0., 0., 0., 900., course, 100.)
                form = Formation.custom(right, aft, lift)
                start = frame(right, -aft, lift, course=course)
                route = pilot.Follower.from_track(200, start, HELLCAT, [(0., leader)])
                route.fast = fast
                route.select(form)
                for i in range(1, 18):
                    s = frame(right, -aft + i*4., lift, course=course, game=i*.04)
                    origin = frame(0., i*4., course=course)
                    o = leader._replace(x=origin.x, z=origin.z, t=s.game)
                    n = route.step(s, o)
                    assert form.matches(n) and n.maneuver == 'FINAL'
                    assert n.slot_age_s == 0. and n.lift_m == lift
                    for v in (n.slot_error_m, n.lateral_error_m, n.along_error_m,
                              n.slot_vy_mps, n.preview_vy_mps, n.slot_x-s.x, n.slot_z-s.z):
                        close(v, 0.)
                    close(n.separation_m, hypot(right, aft))
                    close(n.slot_altitude_m, s.altitude)
                    route.history.append(n)
                # Reacquisition preserves the requested station, never the old assist.
                resumed = route.reacquire(s, [(0., o)], same_leader=True)
                assert resumed.form == form and resumed.history is route.history
                assert not resumed.assist or not resumed.assist.samples
                # Applying height only must neither re-plan the passing side nor
                # differentiate a discontinuous altitude request as a climb.
                join = route.join
                route.select(Formation.custom(right, aft, 5))
                assert route.join is join
                for j, value in enumerate((5, 0, -25), 18):
                    own = frame(right, -aft + j*4., lift, course=course, game=j*.04)
                    origin = frame(0., j*4., course=course)
                    o = leader._replace(x=origin.x, z=origin.z, t=own.game)
                    n = route.step(own, o, **({} if j==18 else {'lift_m': value}))
                    close(n.slot_altitude_m, 900.+value)
                    close(n.slot_vy_mps, 0.)
                    close(n.preview_vy_mps, 0.)
                    close(n.slot_error_m, abs(lift-value))
                    route.history.append(n)


def trail(pilot):
    """A 90-degree path distinguishes a delayed Trail from a fixed aft slot."""
    from formation import Formation
    from follower import Observation
    from hold import HELLCAT
    history = [(0., Observation(0., 0., -100., 880., 0., 100.)),
               (100., Observation(1., 0., 0., 890., 0., 100.)),
               (200., Observation(2., 100., 0., 900., 90., 100.))]
    for fast in (False, True):
        for form, x, z, height, age in [
            (Formation('trail', 150, lift_m=20), 0., -46., 905.4, 1.5),
            (Formation.custom(0, 150, 20), -46., 0., 920., 0.),
            (Formation('right', 60, lift_m=-30), 104., -60., 870., 0.),
            (Formation('left', 80, lift_m=0), 104., 80., 900., 0.)]:
            route = pilot.Follower.from_track(200., frame(), HELLCAT, history)
            route.fast = fast
            route.select(form)
            n = route.step(frame(game=.04), history[-1][1]._replace(t=.04, x=104.))
            assert form.matches(n)
            for actual, wanted in zip((n.slot_x, n.slot_z, n.slot_altitude_m, n.slot_age_s),
                                      (x, z, height, age)):
                close(actual, wanted)


def rotating(pilot):
    """A diagonal slot follows the current heading, including across north."""
    from formation import Formation, relative
    from follower import Observation
    from hold import HELLCAT
    for fast in (False, True):
        for direction in (-1, 1):
            form = Formation.custom(120*direction, 90*direction, -25*direction)
            course = (-direction) % 360.
            leader = Observation(0., 0., 0., 900., course, 100., 8.*direction)
            start = frame(form.right, -form.aft, form.lift_m, course=course)
            route = pilot.Follower.from_track(200, start, HELLCAT, [(0., leader)])
            route.fast = fast
            route.select(form)
            rate = 5.*direction
            for i in range(1, 49):
                t = i*.04
                h = (course+rate*t) % 360.
                a, w = radians(h), radians(rate)
                c, u = cos(a), sin(a)
                x, z = leader.x + 4.*u, leader.z + 4.*c
                alt = 900. + leader.vertical*t
                leader = leader._replace(t=t, x=x, z=z, altitude=alt, course=h)
                own = replace(start, seq=i, game=t, heading=h,
                    x=x+form.right*c-form.aft*u, z=z-form.right*u-form.aft*c,
                    vx=(100.-w*form.right)*u-w*form.aft*c,
                    vz=(100.-w*form.right)*c+w*form.aft*u,
                    y=alt+form.lift_m, altitude=alt+form.lift_m, vy=leader.vertical)
                n = route.step(own, leader)
                assert form.matches(n) and n.maneuver=='FINAL' and n.slot_age_s==0.
                forward, right = relative(own, leader)
                close(right, form.right)
                close(forward, -form.aft)
                close(n.slot_error_m, 0.)
                close(n.slot_altitude_m, own.altitude)
                route.history.append(n)
            if fast:
                assert abs(n.slot_vy_mps-leader.vertical)<.001


def approach():
    from formation import Formation, Join
    from follower import Observation
    from check_rejoin import make_pair
    o = Observation(0., 0., 0., 900., 0., 100.)
    for sign in (1, -1):
        ahead = Formation.custom(0, -120, 15)
        join = Join()
        _, lane = join.aim(ahead, frame(sign*80., -90.), o)
        assert join.stage == 'PASS' and lane*sign >= 60.
        assert join.aim(ahead, frame(sign*85., 80.), o) == (0., 0)
        assert join.stage == 'FINAL'
        aft = Formation.custom(0, 100, -30)
        back, lane = join.aim(aft, frame(sign*80., 20.), o)
        assert join.stage=='DROP BACK' and back>125. and lane*sign>0.
        assert join.aim(aft, frame(sign*80., -100.), o)==(0., 0)
        diagonal = Formation.custom(100*sign, 120, 30)
        join = Join()
        _, lane = join.aim(diagonal, frame(-sign*100., 0.), o)
        assert join.stage == 'DROP BACK' and sign*lane < 0.
        assert join.aim(diagonal, frame(-sign*100., -155.), o)==(200., sign*100.)
        assert join.stage == 'ALIGN'
        assert join.aim(diagonal, frame(sign*100., -155.), o)==(0., sign*100.)
        assert join.stage == 'FINAL'
        # Just inside the lateral 60 m boundary, a small forward component
        # must not turn a side change into a crossing in front of the leader.
        for lateral, longitudinal in [(59,-11),(59,11),(45,-40),(43,43)]:
            near = Formation.custom(sign*lateral, longitudinal)
            join = Join()
            back, lane = join.aim(near, frame(-sign*100., 0.), o)
            assert join.stage=='DROP BACK' and back==200. and sign*lane<0.
            assert join.aim(near,frame(-sign*100.,-160.),o)==(200.,sign*lateral)
            assert join.stage=='ALIGN'
            assert join.aim(near,frame(sign*lateral,-160.),o)==(0.,sign*lateral)
            assert join.stage=='FINAL'
        # Rejoin clearance references the leader even for a diagonal custom slot.
        s, side = make_pair(sign, 'ALIGN')
        slot = side._replace(formation='custom', spacing_m=diagonal.spacing,
                             along_error_m=side.along_error_m+diagonal.aft,
                             requested_right_m=diagonal.offset, requested_aft_m=diagonal.aft,
                             lift_m=30)
        a, b = Rejoin(), Rejoin()
        for i in range(20):
            sample = replace(s, game=s.game+i*.04)
            normal = a.apply(sample, side)
            adjusted = b.apply_formation(sample, slot, diagonal)
            assert adjusted._replace(slot_turn_dps=slot.slot_turn_dps) == slot
            close(adjusted.slot_turn_dps, normal.slot_turn_dps)
        assert abs(adjusted.slot_turn_dps) > abs(slot.slot_turn_dps)


def keys(pilot, panel):
    from formation import Formation
    key = SimpleNamespace(code=None)
    kb = SimpleNamespace(down=lambda n: n==key.code, focused=lambda: True, menu=lambda: False)
    session = pilot.Session(kb, pilot.profile()[0], False)
    ui = panel.Panel()
    ui.commands.put(Formation('left', 150, lift_m=5))
    ui.commands.put(Formation.custom(-72, 80, -25))
    ui.poll(session, .1)
    assert session.form == Formation.custom(-72, 80, -25)
    assert ui.sizes==dict(left=150, right=150, trail=200)
    for i, mode in enumerate(('left','trail','right')):
        key.code = 0x74+i
        ui.poll(session, 1.+i)
        assert session.form == Formation(mode, ui.sizes[mode], lift_m=-25)
    assert ui.snapshot['right']==150 and ui.snapshot['lift_m']==-25


def run(pilot, panel):
    geometry(pilot)
    trail(pilot)
    rotating(pilot)
    approach()
    keys(pilot, panel)
    print('Passed 3D position bounds, rotations, height changes, Trail, side passes, rejoin and F5-F7.')
