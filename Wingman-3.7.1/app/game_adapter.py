"""Dry-run interface for other games. No plugin, sockets, key names or I/O.

An adapter reports two time-aligned motions and maps Guidance to its game's
own actuators. SimplePlanes uses its existing path and join logic in tight.py.
"""

from collections import deque
from dataclasses import dataclass
from math import hypot, isfinite
from formation_core import Director, Motion, Slot, wrap


@dataclass(frozen=True)
class Coordinates:
    """Signed one-based indices of east, north and up in game vectors."""

    east: int
    north: int
    up: int
    metres_per_unit: float = 1.0
    mps_per_velocity_unit: float = 1.0

    def __post_init__(self):
        axes = self.east, self.north, self.up
        if any(type(i) is not int for i in axes) or sorted(map(abs, axes)) != [1, 2, 3]:
            raise ValueError("Choose each coordinate axis exactly once")
        for scale in (self.metres_per_unit, self.mps_per_velocity_unit):
            if not isfinite(scale) or scale <= 0:
                raise ValueError("Scales must be finite and positive")

    def vector(self, values, scale):
        if len(values) != 3 or not all(isfinite(v) for v in values):
            raise ValueError("Expected a finite 3D vector")
        return tuple(
            values[abs(i) - 1] * (scale if i > 0 else -scale)
            for i in (self.east, self.north, self.up)
        )

    def motion(self, position, velocity):
        return Motion(
            *self.vector(position, self.metres_per_unit),
            *self.vector(velocity, self.mps_per_velocity_unit),
        )


@dataclass(frozen=True)
class Station:
    """Fixed right/aft offset OR distance back along the recorded path."""

    right: float = 0.0
    aft: float = 0.0
    above: float = 0.0
    trail: float = 0.0

    def __post_init__(self):
        if not all(isfinite(v) for v in vars(self).values()):
            raise ValueError("Invalid station")
        if self.trail and (self.right or self.aft):
            raise ValueError("Trail follows the recorded path. Use aft for a fixed offset.")
        if not 60 <= (self.trail or hypot(self.right, self.aft)) <= 300:
            raise ValueError("Choose 60 to 300 metres of horizontal spacing")


class FormationAdapter:
    """Reference adapter for a verified, already airborne pair, near station.

    Return None on a gap, while the path warms up, or outside the guidance
    envelope. The host must release controls on None, focus loss, manual
    input, pause, identity changes or a missing sample. This is not a pilot.
    """

    def __init__(self, coordinates, *, gravity=9.81):
        self.coordinates = coordinates
        self.director = Director(gravity)
        self.reset()

    def reset(self):
        self.station = None
        self.path = deque()
        self.last_own = None
        self.distance = 0.0
        self.director.reset()

    def _trail(self, leader, station):
        target = self.distance - station.trail
        if self.path[0][0] > target:
            return None
        while len(self.path) > 2 and self.path[1][0] <= target:
            self.path.popleft()
        d0, _, a = self.path[0]
        d1, _, b = self.path[1]
        u = (target - d0) / (d1 - d0)

        def between(x, y):
            return x + u * (y - x)

        # The point advances by the leader's current distance travelled,
        # but its slope and curvature come from the older path.
        slope = between(a.vu / a.speed, b.vu / b.speed)
        return Slot(
            between(a.east, b.east),
            between(a.north, b.north),
            between(a.height, b.height) + station.above,
            a.course + u * wrap(b.course - a.course),
            leader.speed,
            leader.speed * slope,
            leader.speed * wrap(b.course - a.course) / (d1 - d0),
            trail=True,
        )

    def sample(self, time, own_position, own_velocity, lead_position, lead_velocity, station):
        try:
            own = self.coordinates.motion(own_position, own_velocity)
            leader = self.coordinates.motion(lead_position, lead_velocity)
        except (TypeError, ValueError):
            self.reset()
            raise
        if (
            not isfinite(time)
            or min(own.speed, leader.speed) < 20.0
            or not isinstance(station, Station)
        ):
            self.reset()
            return None
        if self.station != station:
            self.reset()
            self.station = station
        if self.path:
            _, last, prev = self.path[-1]
            dt = time - last
            ds = hypot(leader.east - prev.east, leader.north - prev.north)
            local_step = hypot(own.east - self.last_own.east, own.north - self.last_own.north)
            if (
                not 0.001 <= dt <= 0.21
                or not 0.0 < ds <= max(prev.speed, leader.speed) * dt * 1.32 + 0.4
                or not 0.0 < local_step <= max(own.speed, self.last_own.speed) * dt * 1.32 + 0.4
                or abs(own.height - self.last_own.height)
                > max(abs(own.vu), abs(self.last_own.vu)) * dt + 2.0
                or abs(leader.height - prev.height) > max(abs(leader.vu), abs(prev.vu)) * dt + 2.0
                or abs(wrap(leader.course - prev.course)) > 12.0
            ):
                self.reset()
                return None
            self.distance += ds
        self.last_own = own
        self.path.append((self.distance, time, leader))
        if station.trail:
            slot = self._trail(leader, station)
            if slot is None:
                return None
        else:
            while len(self.path) > 2 and time - self.path[1][1] >= 0.25:
                self.path.popleft()
            _, start, prior = self.path[0]
            if time == start:
                return None
            rate = wrap(leader.course - prior.course) / (time - start)
            slot = Slot.offset(leader, rate, station.right, station.aft, station.above)
        return self.director.update(time, own, leader, slot)
