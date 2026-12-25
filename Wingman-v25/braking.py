"""Predictive speed matching for the SP2 Hellcat in Sport formation."""
import math

from altitude import fraction
from hold import clamp


def capture_speed(command, s, leader, course, along, side, rate, below, slot_vy, lane=0.):
    """Adjust a FINAL target in m/s before the existing Sport speed limiter.

    The game may take seconds to run the throttle down and longer to
    lose speed. Plan for both. Use actual velocity along the slot path
    so a climb, sideslip or a transient yaw cannot masquerade as closure.
    """
    a = math.radians(course)
    forward = s.vx * math.sin(a) + s.vz * math.cos(a)
    # In an outside slot, moving faster than the leader can be exactly
    # right. Match the same arc-speed estimate used for nominal pacing.
    pace = leader - clamp(math.radians(rate) * lane, .18 * leader)
    relative = forward - pace
    if forward <= 0. or relative * along >= 0.:
        return command
    across = s.vx * math.cos(a) - s.vz * math.sin(a)
    angle = abs(math.degrees(math.atan2(across, forward)))
    # Leave small trim corrections alone. Blend out while crossing,
    # following sharp turns, or recovering height from below the slot.
    close = abs(relative)
    weight = fraction(min((close - 6.) / 5., (28. - angle) / 16.,
                          (140. - abs(side)) / 80., (12. - abs(rate)) / 9.))
    if relative > 0.:
        weight *= 1. - fraction(max((below - 8.) / 24., (slot_vy - 3.) / 8.))
    if not weight:
        return command

    # Approximate the game response near 100 m/s. For an approach from
    # ahead, power must come back up before falling through the slot.
    braking = relative > 0.
    accel = .90 if braking else .62
    delay = 4. + 3. * (s.throttle if braking else 1. - s.throttle)
    distance = abs(along)
    # Solve distance = delay * closing + closing^2 / (2 * accel).
    allowance = math.sqrt((accel * delay) ** 2 + 2. * accel * distance) - accel * delay
    # Unwind a little faster if we already exceed that budget. Don't
    # reverse the desired closing direction in an attempt to catch up.
    limit = max(0., allowance - .65 * max(0., close - allowance))
    if braking:
        target = min(command, pace + limit)
    else:
        target = max(command, pace - limit)
    return command + weight * (target - command)
