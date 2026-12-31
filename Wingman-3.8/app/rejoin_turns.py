"""Sport side-slot recovery for the SimplePlanes 2 Wingman controller.

All distances are metres. Angles are degrees. Course and heading increase right,
whereas the game reports a positive bank to the left. No game I/O here.
"""
from math import atan2, cos, degrees, hypot, isfinite, radians, sin


def wrap(angle):
    return (angle + 180.) % 360. - 180.


def fraction(x):
    return min(1., max(0., x))


class Rejoin:
    """Adjust two steering cues only after the installed planner selects its stage."""

    HANDOFF = .60        # seconds to move off the old heading after a shallow crossing
    LEAD_LIMIT = 5.5     # deg/s of preview beyond the delayed ALIGN cue
    LEAD_SLEW = 10.      # deg/s of extra rate per second on entry

    def __init__(self):
        self.drop_frames = self.align_frames = 0
        self.reset()

    def reset(self):
        self.previous = None
        self.entered = None
        self.crossed = False
        self.preview_time = None
        self.heading_delta = self.rate_delta = 0.
        self.frame = None

    def apply_formation(self, s, nav, form, **options):
        """Measure clearance from the aircraft on a custom lateral approach.

        The recovery logic below expects along error relative to the leader
        and spacing measured across its wings. A diagonal slot has neither.
        Keep the real requested position and its errors in the returned sample.
        """
        if nav.formation != 'custom' or abs(form.offset) < 60:
            return self.apply(s, nav, **options)
        side = 'right' if form.offset > 0 else 'left'
        equivalent = nav._replace(formation=side, spacing_m=abs(form.offset),
                                  along_error_m=nav.along_error_m-form.aft)
        result = self.apply(s, equivalent, **options)
        if result is equivalent:
            return nav
        return nav._replace(steer_heading_deg=result.steer_heading_deg,
                            slot_turn_dps=result.slot_turn_dps)

    def apply(self, s, nav, *, automatic=True, retreat_side=0., local_rate=0.):
        old = self.previous
        last = self.frame
        previous_rate = self.rate_delta
        self.heading_delta = self.rate_delta = 0.
        if (not automatic or nav.response != 'Sport'
                or nav.formation not in ('left', 'right')
                or nav.maneuver not in ('FINAL', 'ALIGN', 'DROP BACK')
                or abs(nav.slot_age_s) > .001 or abs(s.bank) >= 85.
                or min(nav.leader_kmh / 3.6, hypot(s.vx, s.vz)) < 30.
                or abs(s.altitude - nav.slot_altitude_m) >= 60.
                or not all(isfinite(x) for x in (
                    s.game, s.bank, s.heading, s.vx, s.vz, s.altitude, local_rate, retreat_side,
                    nav.spacing_m, nav.leader_course_deg, nav.leader_kmh,
                    nav.along_error_m, nav.lateral_error_m, nav.slot_age_s,
                    nav.slot_altitude_m, nav.observed_turn_dps,
                    nav.slot_turn_dps, nav.steer_heading_deg))):
            self.reset()
            return nav

        self.previous, self.frame = nav, s.game
        if nav.maneuver != 'ALIGN':
            self.preview_time = None
        if (old is None or not 0. < s.game - last <= .21
                or (nav.formation, nav.spacing_m) != (old.formation, old.spacing_m)
                or nav.maneuver == 'FINAL'):
            self.entered = None
            self.crossed = False
            self.preview_time = None
            return nav

        side = 1. if nav.formation == 'right' else -1.
        course = degrees(atan2(s.vx, s.vz))
        gap = wrap(nav.leader_course_deg - course)
        closing = hypot(s.vx, s.vz) * cos(radians(gap)) - nav.leader_kmh / 3.6
        # Same four-second approach check as Join. Never count opening speed
        # as extra room. Leave the actual retreat and crossing rules untouched.
        room = -nav.along_error_m - 4. * max(0., closing)
        if nav.maneuver == 'DROP BACK':
            if old.maneuver != 'DROP BACK':
                self.crossed = old.maneuver == 'FINAL'
            if self.crossed and side * retreat_side < 0. and old.maneuver == 'DROP BACK':
                offset = -(nav.spacing_m + side * nav.lateral_error_m)
                if offset > 65. and room > 72. and closing < -2.:
                    self.entered = None
                    return self._settle(s, nav, side, gap, offset, abs(retreat_side), room, closing)
            return self._drop(s, nav, old, side, room, gap)

        self.entered = None
        self.crossed = False
        if old.maneuver != 'ALIGN':
            return nav
        return self._align(s, nav, side, room, gap, s.game - last, previous_rate, local_rate)

    def _drop(self, s, nav, old, side, room, gap):
        # A change of side selected by the player starts at PLAN. Only soften
        # an unplanned crossing out of FINAL with the plane already well aft
        # and banked back towards its assigned side. Never cancel DROP BACK.
        across = nav.spacing_m + side * nav.lateral_error_m
        if (room <= 65. or nav.along_error_m > -85. or abs(across) > 20.
                or abs(gap) > 18. or abs(nav.observed_turn_dps) > 3.
                or abs(nav.slot_turn_dps) > 4.):
            self.entered = None
            return nav
        if old.maneuver == 'FINAL':
            before = old.spacing_m + side * old.lateral_error_m
            change = side * wrap(old.steer_heading_deg - nav.steer_heading_deg)
            if (0. < before and -10. <= across <= 0. and room >= 75.
                    and side * s.bank < -12. and 2. < change < 24.):
                self.entered = (self.frame, old.steer_heading_deg)
        if self.entered is None:
            return nav
        start, heading = self.entered
        u = fraction((self.frame - start) / self.HANDOFF)
        delta = side * wrap(heading - nav.steer_heading_deg)
        if u >= 1. or delta <= 0.:
            self.entered = None
            return nav
        # The furthest this blend can steer is the present heading. A request
        # to bank back across the leader must not survive the stage change.
        # The planner's throttle, height and turn-rate targets are untouched.
        to_heading = side * wrap(s.heading - nav.steer_heading_deg)
        if to_heading <= 0.:
            self.entered = None
            return nav
        blend = (1. - u) ** 2 * (1. + 2. * u) * fraction((room - 65.) / 10.)
        self.heading_delta = side * min(to_heading, min(16., delta) * blend)
        self.drop_frames += 1
        return nav._replace(steer_heading_deg=(nav.steer_heading_deg + self.heading_delta) % 360.)

    def _settle(self, s, nav, side, gap, offset, lane, room, closing):
        # Once falling behind, arrest outward drift before overshooting the
        # temporary retreat lane. Never initiate a return across the leader.
        speed = hypot(s.vx, s.vz)
        outward = speed * side * sin(radians(gap))
        excess = offset + 3. * outward - lane
        weight = fraction(min((offset - 65.) / 20., (room - 72.) / 16.,
                              (-closing - 2.) / 4., (outward - 1.) / 5.,
                              (18. - abs(gap)) / 6., (2. - abs(nav.observed_turn_dps)) / 1.5,
                              (2. - abs(nav.slot_turn_dps)) / 1.5))
        if weight <= 0. or excess <= 0.:
            return nav
        self.heading_delta = side * weight * min(6., degrees(atan2(excess, 3. * speed)))
        self.drop_frames += 1
        return nav._replace(steer_heading_deg=(nav.steer_heading_deg + self.heading_delta) % 360.)

    def _align(self, s, nav, side, room, gap, dt, previous_rate, local_rate):
        # The aft target can still be on the previous straight. Feed in part
        # of the leader's observed turn while that delayed rate catches up.
        # Only assist an outside bend that the existing steering agrees with.
        turn = -side
        observed = turn * nav.observed_turn_dps
        delayed = turn * nav.slot_turn_dps
        lag = turn * gap
        bank = -turn * s.bank
        steering = turn * wrap(nav.steer_heading_deg - s.heading)
        progress = turn * local_rate
        # On reversal, never add rate. While the aft cue still asks for the
        # old turn, it can be eased towards zero. Once clear, discard the
        # preview so that it cannot affect the next bend of an S-turn.
        if delayed < -.25 or (observed < -.25 and delayed <= 3.):
            self.preview_time = None
            return nav
        if self.preview_time is not None and self.frame - self.preview_time >= 5.:
            self.preview_time = None
        # The same delayed cue can keep demanding bank as the leader rolls
        # out. A fast-responding follower may already have enough rotation to
        # finish. Remove only the part of the old bend the leader has shed.
        if (self.preview_time is not None and delayed > 3.
                and observed < delayed - 2. and 110. < room < 450.
                and 0. < lag < 40. and 40. < bank < 83. and -18. < steering < 10.):
            weight = fraction(min((10. - steering) / 6., (progress - 10.) / 5.,
                                  (40. - lag) / 8., (bank - 40.) / 15.,
                                  (room - 110.) / 35., (450. - room) / 60.,
                                  (60. - abs(nav.slot_altitude_m - s.altitude)) / 25.))
            trim = weight * min(7., delayed - max(0., observed) - 2.)
            if trim > 0.:
                self.rate_delta = -turn * trim
                self.align_frames += 1
                return nav._replace(slot_turn_dps=nav.slot_turn_dps + self.rate_delta)
        # Allow a small dead band between the two filtered rates, so noise
        # on a steady arc does not keep switching the preview on and off.
        unpreviewed = observed - delayed - .6
        if (observed <= 2. or unpreviewed <= 0.
                or (turn * previous_rate <= 0. and delayed >= .7 * observed)
                or room <= 110. or room >= 450. or not 2. < lag < 52.
                or not 0. < steering < 45. or not -8. < bank < 55.):
            return nav
        weight = fraction(min((observed - 2.) / 3., (lag - 2.) / 5.,
                              (52. - lag) / 12., steering / 2., (45. - steering) / 10.,
                              (room - 110.) / 35., (450. - room) / 60.,
                              (bank + 8.) / 8., (55. - bank) / 15.,
                              (60. - abs(nav.slot_altitude_m - s.altitude)) / 25.))
        # Never stack a new correction on top of the previous output. Demand
        # can fall immediately on rollout, reversal or loss of clearance.
        available = max(0., turn * previous_rate) + self.LEAD_SLEW * dt
        extra = min(available, weight * min(self.LEAD_LIMIT, .8 * unpreviewed))
        if extra <= 0.:
            return nav
        self.rate_delta = turn * extra
        self.preview_time = self.frame
        self.align_frames += 1
        return nav._replace(slot_turn_dps=nav.slot_turn_dps + self.rate_delta)


