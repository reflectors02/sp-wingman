"""Short-lived turn adjustments for SimplePlanes 2 Sport formation flight."""
import math
from hold import clamp
from altitude import fraction


class TurnPlan:
    def __init__(self):
        self.reset()

    def reset(self):
        self.rate_mean = 0.
        self.trail = 0.
        self.last_speed = None

    def lead(self, dt, rate, heading_error, bank):
        """Advance an emerging turn, never a steady bend or opposing correction."""
        self.rate_mean += (1. - math.exp(-dt / .30)) * (rate - self.rate_mean)
        if rate * heading_error <= 0. or rate * self.rate_mean <= 0.:
            return 0.
        growth = abs(rate) - abs(self.rate_mean)
        extra = max(0., min(3., 6. * (abs(rate) - 1.), 7. * (growth - .44)))
        extra *= fraction((35. - abs(bank)) / 15.)
        return math.copysign(min(extra, max(0., 12. - abs(rate))), rate)

    def give_room(self, dt, lane, rate, course_error, speed, along, side):
        """Allow a temporary longitudinal gap on the outside of a turn.

        Keep steering on the current tangent. Rewinding the path here would
        make a wingman that is already late turn even later. Leave the actual
        slot, side changes, height tracking and spacing measurements untouched.
        """
        outside = rate * lane < 0. and rate * course_error < 0.
        near = math.hypot(along, side) < 350. or self.trail > 10.
        demand = 0.
        if outside and near:
            bend = fraction((abs(rate) - 6.) / 4.)
            lag = fraction((abs(course_error) - 7.) / 13.)
            demand = min(155., speed * 1.25) * bend * lag
        # The leader's course can update in bursts. Do not accelerate again
        # during a short, flat sample in the middle of the same turn.
        tau = .55 if demand > self.trail else 2.4
        self.trail += (1. - math.exp(-dt / tau)) * (demand - self.trail)
        if self.trail < .5 and not demand:
            self.trail = 0.
        return self.trail

    def pace(self, dt, command, leader, course_error, along):
        """Blend rejoin speed over an angle range and bound changes per game second."""
        # Brake more if crossing ahead. When far behind, retain enough
        # speed to start closing as the aircraft rolls back on course.
        behind = fraction(-along / 260.)
        cap = max(76., min(leader, 84.), .72 * leader)
        cap += behind * max(0., leader - cap)
        u = fraction((abs(course_error) - 32.) / 53.)
        blend = u * u * (3. - 2. * u)
        goal = max(.72 * leader, command - blend * max(0., command - cap))
        if self.last_speed is not None:
            goal = self.last_speed + clamp(goal - self.last_speed, 12. * dt)
        self.last_speed = goal
        return goal
