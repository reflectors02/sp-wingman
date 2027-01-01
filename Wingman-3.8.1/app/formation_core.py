"""Formation guidance in metres, seconds and degrees. No game or key codes.

Coordinates are east, north, up. Courses and right banks are positive clockwise.
A game adapter supplies a timestamped pair of motions and the requested slot.
"""

from collections import deque
from dataclasses import dataclass
from math import atan2, cos, degrees, exp, hypot, isfinite, radians, sin, sqrt
from turn_forecast import WINDOWS


def wrap(angle):
    return (angle + 180.0) % 360.0 - 180.0


def clamp(x, limit):
    return max(-limit, min(limit, x))


@dataclass(frozen=True)
class Motion:
    east: float
    north: float
    height: float
    ve: float
    vn: float
    vu: float

    @property
    def speed(self):
        return hypot(self.ve, self.vn)

    @property
    def course(self):
        return degrees(atan2(self.ve, self.vn))


@dataclass(frozen=True)
class Slot:
    east: float
    north: float
    height: float
    course: float
    speed: float
    climb: float
    rate: float
    right: float = 0.0
    aft: float = 0.0
    trail: bool = False

    @classmethod
    def offset(cls, leader, rate, right=0.0, aft=0.0, above=0.0):
        """A fixed point in the rotating leader frame, including a diagonal."""
        a = radians(leader.course)
        return cls(
            leader.east + right * cos(a) - aft * sin(a),
            leader.north - right * sin(a) - aft * cos(a),
            leader.height + above,
            leader.course,
            leader.speed,
            leader.vu,
            rate,
            right,
            aft,
        )


@dataclass(frozen=True)
class Guidance:
    time: float
    bank: float  # positive right
    pull: float  # requested normal acceleration, m/s²
    speed: float  # horizontal pace, m/s
    climb: float  # vertical speed request, m/s
    turn: float  # required course rate, degrees/s
    forecast: float  # predicted turn of the leader, degrees/s
    along: float
    cross: float
    above: float
    weight: float


class Director:
    """One instance per follower. Reset when the source or slot changes."""

    def __init__(self, gravity=9.81, predictor=None):
        if not isfinite(gravity) or gravity <= 0.0:
            raise ValueError("Expected positive gravity in metres per second squared")
        self.gravity = gravity
        self.predictor = predictor
        self.reset()

    def reset(self):
        self.history = deque()
        self.accel = 0.0

    def predict(self, rate):
        history = self.history
        now, current = history[-1]
        if self.predictor is None or now - history[0][0] < WINDOWS[-1]:
            return rate
        # Interpolate by game time, not frame number, across the north wrap.
        rates = []
        for age in WINDOWS:
            last, course = now, current.course
            for t, prior in reversed(history):
                if now - t >= age:
                    delta = wrap(course - prior.course) * (now - age - t) / (last - t)
                    rates.append(wrap(current.course - prior.course - delta) / age)
                    break
                last, course = t, prior.course
        total = self.predictor(rates)
        if not isfinite(total):
            return rate
        return rate + clamp(total - rate, 3.0)

    def update(self, time, own, leader, slot):
        if not all(
            isfinite(v)
            for v in (time, *vars(own).values(), *vars(leader).values(), *vars(slot).values())
        ):
            self.reset()
            return None
        if min(own.speed, leader.speed, slot.speed) < 20.0:
            self.reset()
            return None
        if self.history:
            then, previous = self.history[-1]
            dt = time - then
            if not 0.001 <= dt <= 0.21 or abs(wrap(leader.course - previous.course)) > 12.0:
                self.reset()
                return None
            else:
                self.accel += (1.0 - exp(-dt / 0.65)) * (
                    clamp((leader.speed - previous.speed) / dt, 4.0) - self.accel
                )
        self.history.append((time, leader))
        while len(self.history) > 2 and self.history[1][0] < time - WINDOWS[-1]:
            self.history.popleft()
        span = time - self.history[0][0]
        if span < 0.15:
            return None

        a = radians(slot.course)
        x, z = own.east - slot.east, own.north - slot.north
        along = x * sin(a) + z * cos(a)
        cross = x * cos(a) - z * sin(a)
        above = own.height - slot.height
        heading = wrap(slot.course - own.course)
        weight = max(
            0.0,
            min(
                1.0,
                (span - 0.15) / 0.35,
                (75.0 - abs(heading)) / 25.0,
                (420.0 - abs(along)) / 160.0,
                (225.0 - abs(cross)) / 90.0,
                (150.0 - abs(above)) / 70.0,
            ),
        )
        if weight <= 0.0:
            return None
        forecast = slot.rate if slot.trail else self.predict(slot.rate)
        rate = radians(forecast)
        forward = slot.speed - rate * slot.right
        sideways = -rate * slot.aft
        # If late on a bend, aim a little farther into it to shorten the
        # intercept. Do not change the actual target or the reported error.
        across = own.ve * cos(a) - own.vn * sin(a)
        behind = min(120.0, max(0.0, -along))
        target = sideways + 0.65 * rate * behind - clamp(0.21 * cross, 35.0)
        lateral = own.speed * rate + 0.56 * (target - across)
        # The leader can turn through an inside position faster than the
        # follower can roll. Anticipate loss of lateral spacing on this
        # side only. A crossing still belongs to the existing join planner.
        if slot.right * forecast > 0.0 and not slot.trail:
            side = 1.0 if slot.right > 0.0 else -1.0
            present = side * (slot.right + cross)
            relative = side * (across - sideways - rate * along)
            if present > 0.0 and relative < 0.0 and abs(along - slot.aft) < 100.0:
                projected = present + 3.0 * relative
                margin = min(60.0, 0.95 * abs(slot.right))
                pressure = max(0.0, min(12.0, (margin - projected) * 0.55, -relative))
                lateral += side * pressure
        vertical = slot.climb - clamp(0.32 * above, 24.0)
        # Let the climb catch up more gradually if losing ground. This can
        # request level flight but never start a descent for extra speed.
        if own.height > 250.0 and along < 0 and 0.0 < slot.climb < 16.0 and abs(forecast) < 3.0:
            # At low speed, estimate the height equivalent of the missing
            # kinetic energy (v * delta-v / g). Flatten the climb until
            # approach speed recovers. Blend out as more power is available.
            deficit = forward - own.speed
            short = max(0.0, deficit + min(2.5, -along * 0.045))
            reserve = min(24.0, short * own.speed / self.gravity, -along * 0.60)
            cruise = min(14.0, 4.0 * max(0.0, deficit - 0.5), -along * 0.45)
            low = max(0.0, min(1.0, (95.0 - own.speed) / 15.0))
            offset = low * reserve + (1.0 - low) * cruise
            vertical = min(vertical, max(0.0, vertical - 0.32 * offset))
        # Near a straight dive, unloading the wings should not turn a tiny
        # lateral correction into a large bank via a near-zero denominator.
        support = (1.5 if abs(forecast) > 2.0 else 8.0) * (self.gravity / 9.81)
        up = max(support, self.gravity + 0.45 * (vertical - own.vu))
        bank = clamp(degrees(atan2(lateral, up)), 84.0)
        pull = hypot(lateral, up)
        budget = min(0.145 * abs(along), sqrt(1.5 * abs(along)), 18.0)
        close = budget if along < 0 else -budget
        speed = max(0.72 * leader.speed, hypot(forward, sideways) + close + 3.7 * self.accel)
        return Guidance(
            time,
            bank,
            pull,
            speed,
            vertical,
            degrees(lateral / own.speed),
            forecast,
            along,
            cross,
            above,
            weight,
        )
