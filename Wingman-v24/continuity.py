"""Verify short interruptions in SimplePlanes 2's two local telemetry streams."""
from math import dist, hypot
from hold import discontinuity

# Deadline from the last accepted pair, not from the last retry.
# All held keys are released by the original 180 ms stale-data check.
WINDOW = .52
FRESH = .10


def position_error(a, b, dt):
    predict = tuple(x + .5 * (v + w) * dt for x, v, w in zip(
        (a.x, a.y, a.z), (a.vx, a.vy, a.vz), (b.vx, b.vy, b.vz)))
    return dist(predict, (b.x, b.y, b.z))


def leader_continuous(old, new, dt):
    predicted = tuple(p + .5 * (v + w) * dt
                      for p, v, w in zip(old.other, old.velocity, new.velocity))
    return (dist(new.other, predicted) <= max(6., .055 * hypot(new.velocity[0], new.velocity[2]))
            and dist(new.velocity, old.velocity) <= 15.
            and (hypot(*new.velocity) <= 35. or dist(new.other, old.other) >= .01))


class ResumeCheck:
    """Collect two fresh, advancing matches without changing the accepted route."""
    def __init__(self, epoch):
        self.epoch = epoch
        self.first = None
        self.detail = ''
        self.worst_skew = 0.

    def wait(self, why, first=None):
        self.detail = why
        self.first = first
        return False

    def ready(self, session, m, at, now):
        old, roster = session.matched, session.roster
        if (roster.epoch != self.epoch or m.flight_key != old.flight_key or
                m.leader_id is None or m.leader_id != old.leader_id or
                m.leader_id != roster.selected or
                roster.local != m.key[0 if m.key[-1] == 'a' else 1]):
            raise ValueError('Aircraft identity changed during signal check')
        s, last = m.frame, old.frame
        dt, wall = s.game - last.game, at - session.arrival
        skew = abs(dt - wall)
        self.worst_skew = max(self.worst_skew, skew)
        if not 0. < dt <= WINDOW or not 0. < now - session.arrival <= WINDOW:
            raise ValueError('Signal check expired')
        if (not 0. <= now - at <= FRESH or not 0. <= now - session.raw_at <= FRESH or
                abs(session.raw_frame.game - s.game) > .10 or
                m.probe_seq <= old.probe_seq):
            return self.wait('Waiting for fresh local and leader samples')
        if discontinuity(last, s, max_step=WINDOW, max_seq=20) or position_error(last, s, dt) > 8.:
            raise ValueError('Local motion changed during signal check')
        if not leader_continuous(old, m, dt):
            return self.wait('Leader motion still inconsistent')

        # A delayed game frame can be followed by a catch-up frame. Compare
        # elapsed time from the original pair, not just one frame interval.
        # Never let an isolated reading or a burst of queued packets resume.
        if self.first is None:
            return self.wait('Checking next frame', (m, at))
        start, start_at = self.first
        span = s.game - start.frame.game
        if span <= 0. or m.probe_seq <= start.probe_seq or s.seq <= start.frame.seq:
            return self.wait('Waiting for advancing frames', self.first)
        if at - start_at < .02 or span < .02:
            return self.wait('Waiting for live clock', self.first)
        if (at - start_at > .18 or discontinuity(start.frame, s) or
                position_error(start.frame, s, span) > 8. or
                not leader_continuous(start, m, span)):
            return self.wait('Checking consecutive motion', (m, at))
        if skew > .10 or abs((s.game - session.start_game) - (now - session.at)
                            - session.clock_offset) > .20:
            return self.wait('Clocks still catching up', (m, at))
        return True
