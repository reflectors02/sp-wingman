"""Offline Sport speed-matching tests. No game or Windows input."""
from dataclasses import replace
import math

from braking import capture_speed
from hold import Frame, Hold
from sport import TurnPlan


def frame(speed=120., throttle=1.):
    return Frame(1, 0., -100., 1100., -360., 0., 0., speed, 1100.,
                 0., 0., 0., throttle, 0., 0., 0.)


def approach(predict, idle, slew):
    # A straight 360 m catch-up at +20 m/s, similar to the logged chase.
    # Isolate the speed loop by keeping heading and height fixed. The
    # synthetic throttle follows the same fractional tap lengths as Hold.
    s = frame()
    hold = Hold(s)
    hold.fast = hold.following = True
    plan = TurnPlan()
    sign = until = 0.
    first_cut = None
    ahead = []
    dt = .04
    for i in range(2000):
        t = dt * i
        along = s.z - 100. * t
        ahead.append(along)
        # v2.2 Sport nominal pacing with no bend or lateral correction.
        closing = (min(-along / 10., 36., math.sqrt(-1.9 * along))
                   if along < 0. else max(-28., -along / 14.))
        cmd = 100. + closing
        if predict:
            cmd = capture_speed(cmd, s, 100., 0., along, 0., 0., 0., 0., lane=-100.)
        hold.spd = plan.pace(dt, cmd, 100., 0., along)
        for tap in hold.commands(s, t, ('roll', 'pitch')):
            assert tap.axis == 'throttle'
            sign, until = tap.direction, t + tap.seconds
            if sign < 0 and first_cut is None:
                first_cut = t
        power = s.throttle + sign * slew * min(dt, max(0., until - t))
        power = min(1., max(0., power))
        accel = (.616 + idle) * power - idle - .0186 * (s.vz - 100.)
        s = replace(s, seq=s.seq+1, game=t+dt, throttle=power,
                    vz=s.vz+accel*dt, z=s.z+s.vz*dt)
    return first_cut, max(ahead), max(map(abs, ahead[-250:]))


def run():
    def adjusted(s, distance=150., side=0., rate=0., below=0., vy=0., lane=0.):
        return capture_speed(120., s, 100., 0., -distance, side, rate, below, vy, lane)

    s = frame()
    assert 100. <= adjusted(s, 60.) < adjusted(s, 180.) < adjusted(s, 360.) < 120.
    assert adjusted(s, 1000.) == 120.
    assert adjusted(s, 360.) < adjusted(replace(s, throttle=0.), 360.)
    assert adjusted(s, -50.) == 120.
    assert adjusted(s, side=180.) == adjusted(s, rate=14.) == 120.
    assert adjusted(s, below=60.) == adjusted(s, vy=15.) == 120.
    assert adjusted(frame(105.)) == adjusted(replace(s, vz=-120.)) == 120.
    assert adjusted(replace(s, vz=100., vy=45.)) == 120.
    assert adjusted(replace(s, vx=100., vz=120.)) == 120.
    assert adjusted(replace(s, heading=135.)) == adjusted(s)
    # Along-track closing speed is independent of the game coordinate axes.
    for course in (45., 150., 270., 359.):
        a = math.radians(course)
        rotated = replace(s, vx=120.*math.sin(a), vz=120.*math.cos(a))
        assert abs(capture_speed(120., rotated, 100., course, -150., 0., 0., 0., 0.) - adjusted(s)) < 1e-6
    # Matching a faster outside arc must not trigger speed reduction.
    for sign in (-1, 1):
        assert adjusted(frame(110.), rate=4.*sign, lane=-150.*sign) == 120.
    # Already ahead and losing speed rapidly. Restore power before crossing.
    reverse = capture_speed(88., frame(85., 0.), 100., 0., 75., 0., 0., 0., 0.)
    assert 88. < reverse <= 100.
    for idle, slew in ((.72, .5), (1., .35), (1., .5), (1., .58), (1.4, .5)):
        old, overshoot, _ = approach(False, idle, slew)
        new, peak, final = approach(True, idle, slew)
        assert new < old and peak < overshoot and final < 15., (idle, slew, peak, final)
    print('Passed predictive speed matching, mirrored turns, climbs and five simulated throttle responses.')


if __name__ == '__main__':
    run()
