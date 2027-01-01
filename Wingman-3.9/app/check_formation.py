"""Run the same Sport guidance on invented game frames. Never sends keys."""

from dataclasses import replace
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from formation_core import Director, Motion, Slot
from game_adapter import Coordinates, FormationAdapter, Station
from turn_forecast import linear, load_model
import tight


def test_forecast():
    predictor = tight.FORECAST
    assert predictor([0.0] * 4) == 0.0
    for rates in ([7.0, 8.0, 8.0, 9.0], [2.0, 4.0, -1.0, -5.0], [100.0] * 4):
        assert math.isclose(predictor(rates), -predictor([-x for x in rates]), abs_tol=1e-9)
    with TemporaryDirectory() as temp:
        path = Path(temp) / "sample.json"
        assert load_model(path) is linear
        for invalid in (
            "invalid",
            "null",
            "[[1.0]]",
            "[" + ",".join(["[0,0,0,0,0,NaN]"] * 12) + "]",
        ):
            path.write_text(invalid)
            assert load_model(path) is linear
    for side in (1, -1):
        observed = []

        def extreme(rates):
            observed.append(rates)
            return side * 900.0

        d = Director(predictor=extreme)
        for i in range(61):
            t = 0.04 * i
            angle = math.radians(side * (t - 1.0) * 6.0)
            lead = Motion(0.0, 0.0, 900.0, 100.0 * math.sin(angle), 100.0 * math.cos(angle), 0.0)
            slot = Slot.offset(lead, side * 6.0, right=-side * 100.0)
            own = replace(lead, east=slot.east, north=slot.north)
            g = d.update(t, own, lead, slot)
        assert observed and all(abs(x - side * 6.0) < 1e-6 for x in observed[-1])
        assert g.forecast == side * 9.0 and g.bank * side > 0.0 and g.speed > 100.0
        assert g.along == g.cross == 0.0
        assert d.update(t + 0.04, own, lead, replace(slot, trail=True)).forecast == side * 6.0
        assert d.update(t + 0.26, own, lead, slot) is None
        assert d.update(t + 0.26, own, lead, slot) is None
        assert d.update(t + 0.3, replace(own, ve=math.nan), lead, slot) is None
        assert not d.history


def test_adapters():
    # Same physical flight in x-right/y-up/z-forward metres and in
    # x-forward/y-right/z-up centimetres. No live game API assumed.
    a = FormationAdapter(Coordinates(1, 3, 2))
    b = FormationAdapter(Coordinates(2, 1, 3, 0.01, 0.01))
    for station in (Station(right=100), Station(right=-100, aft=40, above=10), Station(trail=120)):
        for i in range(100):
            t = i * 0.04
            z = 100.0 * t
            x, y, w = (
                station.right + 2.0,
                900.0 + station.above,
                z - station.aft - station.trail - 8.0,
            )
            ga = a.sample(t, (x, y, w), (0, 0, 100), (0, 900, z), (0, 0, 100), station)
            gb = b.sample(
                t,
                (100 * w, 100 * x, 100 * y),
                (10000, 0, 0),
                (100 * z, 0, 90000),
                (10000, 0, 0),
                station,
            )
            assert (ga is None) == (gb is None)
            if ga:
                assert all(math.isclose(v, vars(gb)[k], abs_tol=1e-8) for k, v in vars(ga).items())
        assert ga and abs(ga.along + 8.0) < 1e-6 and abs(ga.cross - 2.0) < 1e-6
        assert ga.bank < 0 and ga.speed > 100 and abs(ga.above) < 1e-6
    assert a.sample(5.0, (x, y, w), (0, 0, 100), (0, 900, z), (0, 0, 100), station) is None
    assert not a.path
    s = Station(right=100)
    a.sample(0.0, (100, 900, 0), (0, 0, 100), (0, 900, 0), (0, 0, 100), s)
    assert a.sample(0.04, (100, 900, 400), (0, 0, 100), (0, 900, 4), (0, 0, 100), s) is None
    assert not a.path
    for invalid in (
        lambda: Coordinates(1, -1, 3),
        lambda: Coordinates(1, 2, 3, 0),
        lambda: Station(trail=120, right=60),
        lambda: Station(right=0),
    ):
        try:
            invalid()
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid game adapter settings accepted")


def test_geometry():
    for side in (-1, 1):
        leader = Motion(0.0, 0.0, 900.0, 0.0, 100.0, 0.0)

        def guide(own, slot):
            director = Director()
            for i in range(16):
                g = director.update(0.04 * i, own, leader, slot)
            return g

        # Same lateral error. On a narrow inside lane, anticipate running
        # through the leader sooner than on a wide lane.
        own = replace(leader, east=side * 48.0, ve=-side * 9.0)
        lane = Slot.offset(leader, side * 6.0, right=60.0 * side)
        inside = guide(own, lane)
        wider = guide(
            replace(own, east=side * 188.0), replace(lane, east=side * 200.0, right=side * 200.0)
        )
        assert side * inside.turn > side * wider.turn > 0.0 and inside.speed < leader.speed
        assert abs(inside.cross) == abs(wider.cross) == 12.0
        # The leader dives straight. A small miss should not cause a hard roll.
        descent = guide(
            replace(own, east=side * 62.0, ve=0.0), replace(lane, rate=0.0, climb=-55.0)
        )
        assert abs(descent.bank) < 3.0 and descent.climb == -55.0
        # Slower climb correction may level out but cannot force a dive.
        slow = guide(
            replace(own, east=side * 60.0, north=-60.0, vn=91.0, ve=0.0),
            replace(lane, rate=0.0, climb=3.0),
        )
        assert 0.0 <= slow.climb <= 3.0


def test_curved_path():
    # A second game's Y points east and negative X points north. Its
    # positions are centimetres, but its velocities are kilometres/hour.
    bridge = FormationAdapter(Coordinates(2, -1, 3, 0.01, 1.0 / 3.6))
    for sign in (-1, 1):
        omega = math.radians(sign * 6.0)
        radius = 100.0 / omega

        def point(t, offset=0.0):
            a = omega * (t - 2.0)
            x = radius - (radius - offset) * math.cos(a)
            z = (radius - offset) * math.sin(a)
            v = 100.0 - offset * omega
            pos = (-100 * z, 100 * x, 100 * (1200 + 3 * t))
            vel = (-3.6 * v * math.cos(a), 3.6 * v * math.sin(a), 10.8)
            return pos, vel

        for station in (Station(right=sign * 100.0), Station(trail=150.0)):
            t = 0.0
            for i in range(140):
                t += (0.032, 0.048, 0.04)[i % 3]
                own = point(t - station.trail / 100.0, station.right)
                g = bridge.sample(t, *own, *point(t), station)
                if i == 0:
                    assert g is None
            assert g and g.weight == 1.0 and sign * g.bank > 0.0
            assert math.hypot(g.along, g.cross, g.above) < 0.01
            assert abs(g.speed - (100.0 - omega * station.right)) < 0.01
            assert abs(g.turn - sign * 6.0) < 0.01 and abs(g.climb - 3.0) < 0.01


def test_sport_report():
    history, diagnostics, rows = [], [], []
    assert not tight.sport_report(history, diagnostics, rows)
    for t, (phase, error, mode) in enumerate(
        [
            ("JOINING", 350, "Sport"),
            ("IN FORMATION", 8, "Sport"),
            ("REJOINING", 90, "Sport"),
            ("MANUAL", 750, "Sport"),
            ("REPOSITIONING", 25, "Sport"),
            ("WAITING FOR MAC", 850, "Sport"),
            ("IN FORMATION", 15, "Classic"),
            ("RECOVERING", 180, "Sport"),
            ("IN FORMATION", 5, "Sport"),
        ]
    ):
        history.append(SimpleNamespace(slot_error_m=error, response=mode))
        diagnostics.append([None] * 7 + [phase])
        rows.append([t])
    report = " ".join(tight.sport_report(history, diagnostics, rows))
    assert "4 automatic samples" in report and "mean 32.0 m" in report
    assert "95th percentile 90.0 m" in report and "peak 90.0 m at 2.0 s" in report
    assert "within 10 m 50.0%" in report and "within 25 m 75.0%" in report


def test_trail_power():
    from hold import Tap
    from servo import SportServo

    form = SimpleNamespace(mode="trail", spacing=150)
    route = SimpleNamespace(form=form, path=[(0, SimpleNamespace(speed=100.0))])
    h = SimpleNamespace(turn_route=route, preview_vy=-25.0, mac_rate=0.4)
    s = SimpleNamespace(vx=0.0, vz=100.0, vy=-12.0, bank=1.0, throttle=0.4)
    g = SimpleNamespace(weight=1.0, along=12.0, cross=5.0, turn=1.0)
    roll = Tap("roll", 1, 0.15)

    def test(*, blocked=(), time=3.0, direction=-1, keep=False):
        cut = Tap("throttle", direction, 0.1)
        taps = [roll, cut]
        h.due = {"throttle": 3.32}
        SportServo.trail_power(h, s, time, g, {"throttle": 2.9}, blocked, taps)
        assert taps == ([roll, cut] if keep else [roll])
        assert h.due["throttle"] == (3.32 if keep else 2.9)

    test()
    test(keep=True, direction=1)
    test(keep=True, blocked=("throttle",))
    test(keep=True, time=2.7)
    for obj, field, value in (
        (s, "throttle", 0.95),
        (s, "vz", 130.0),
        (s, "bank", 35.0),
        (h, "preview_vy", -14.0),
        (h, "mac_rate", -6.0),
        (g, "along", 52.0),
        (g, "cross", 60.0),
        (g, "weight", 0.5),
        (form, "mode", "right"),
    ):
        original = getattr(obj, field)
        setattr(obj, field, value)
        test(keep=True)
        setattr(obj, field, original)


def run(pilot):
    from hold import Frame, HELLCAT, Hold
    from follower import Observation, Follower
    from formation import Formation

    test_forecast()
    test_adapters()
    test_geometry()
    test_curved_path()
    test_sport_report()
    test_trail_power()
    print("Passed forecast symmetry, history, angle wrap, fallback and coordinate conversions.")
    # Compare the two actual planner classes. Steering/speed may change,
    # but the target, formation, error metric and Classic must not.
    for side in (-1, 1):
        initial = Frame(
            0,
            0.0,
            side * 104.0,
            900.0,
            -10.0,
            0.0,
            0.0,
            100.0,
            900.0,
            0.0,
            0.0,
            0.0,
            0.65,
            0.0,
            0.0,
            0.0,
        )
        first = Observation(0.0, 0.0, 0.0, 900.0, 0.0, 100.0, 0.0)
        form = Formation("left" if side < 0 else "right", 100)
        for fast in (True, False):
            routes = [
                cls.from_track(200.0, initial, HELLCAT, [(0.0, first)])
                for cls in (tight.PrecisionFollower(Follower, precision=False), pilot.Follower)
            ]
            for route in routes:
                route.fast = fast
                route.select(form)
            for i in range(1, 61):
                frame = replace(initial, seq=i, game=0.04 * i, z=4.0 * i - 10.0)
                leader = first._replace(t=frame.game, z=4.0 * i)
                before, after = [r.step(frame, leader) for r in routes]
                for r, nav in zip(routes, (before, after)):
                    r.history.append(nav)
                assert before._replace(commanded_kmh=after.commanded_kmh) == after
            route = routes[-1]
            if not fast:
                assert route.guidance is None and before == after
                continue
            assert route.guidance and after.commanded_kmh > before.commanded_kmh
            assert math.isclose(after.slot_error_m, math.hypot(10.0, 4.0))
            assert route.guidance.bank * side < 0.0
            # A real Hold and simulated input feedback, including blocked
            # axes and the early release pathway for long taps.
            demand = replace(route.guidance, bank=side * 65.0, turn=side * 12.0, climb=22.0)
            start = replace(frame, game=frame.game - 0.04, seq=frame.seq - 1)

            def control(
                cls, *, gap=False, stale=False, blocked=(), fast=True, link=False, future=False
            ):
                h = cls(start)
                h.turn_route = SimpleNamespace(
                    guidance=replace(demand, time=demand.time + int(stale)), rollout=route.rollout
                )
                h.roll_response.samples.extend((30.0, 30.0))
                h.roll_response.gain = 30.0
                h.fast, h.following, h.link_hold = fast, True, link
                h.track_span = 0.6
                h.hdg = h.slot_course_deg = side * 18.0
                h.turn_rate = h.mac_rate = side * 12.0
                h.slot_alt = h.alt = frame.altitude
                if future:
                    h.due = dict.fromkeys(h.due, 20.0)
                current = replace(frame, game=frame.game + (0.30 if gap else 0.0))
                return h, h.commands(current, 2.0, blocked)

            h, taps = control(pilot.Hold)
            assert h.servo.active
            roll = next(k for k in taps if k.axis == "roll")
            assert roll.direction == side and 0.18 < roll.seconds <= 1.2
            assert all(k.seconds <= 1.3 for k in taps)
            assert h.servo.pitch and h.keep_pitch(1)
            busy = ("roll", "pitch", "throttle")
            # A lost packet or a newly unreachable navigation target must
            # stop renewal even while both feedback channels remain busy.
            held, _ = control(pilot.Hold)
            assert not held.commands(replace(frame, game=frame.game + 0.04), 2.04, busy)
            assert not held.keep_pitch(1) and not held.roll_demand
            h.clear_turn()
            assert not h.commands(replace(frame, game=frame.game + 0.04), 2.04, busy)
            assert not h.keep_pitch(1) and not h.roll_demand
            baseline = tight.PrecisionHold(Hold, precision=False)
            for options in (
                dict(stale=True),
                dict(gap=True),
                dict(fast=False),
                dict(link=True),
                dict(blocked=busy),
                dict(future=True),
            ):
                h, taps = control(pilot.Hold, **options)
                old, prior = control(baseline, **options)
                assert taps == prior and h.due == old.due
            demand = replace(demand, bank=0.0, turn=0.0, climb=-55.0)
            h, taps = control(pilot.Hold)
            push = next(k for k in taps if k.axis == "pitch")
            assert push.direction == -1 and 0.18 < push.seconds <= 0.27 and h.keep_pitch(-1)
            h.turn_route.guidance = replace(demand, time=frame.game + 0.04, climb=5.0)
            assert not h.commands(replace(frame, game=frame.game + 0.04), 2.04, busy)
            assert not h.keep_pitch(-1)
            route.select(Formation("trail", 100))
            nav = route.step(replace(frame, game=2.44, z=234.0), first._replace(t=2.44, z=244.0))
            assert route.guidance is None
    print(
        "Passed Sport slot invariants, mirrored commands, blocked axes, resets, Classic and link hold."
    )
