"""Short-horizon Sport corrections for the SimplePlanes 2 wingman.

Use game seconds, metres and degrees. Positive course rate turns right.
Game bank has the opposite sign. The join planner owns the requested slot
and the input scheduler owns every press and release.
"""
from collections import deque
from dataclasses import replace
from math import atan2, copysign, degrees, hypot, isfinite, radians


def unit(x):
    return max(0., min(1., x))


class Anticipation:
    """One short history per follower. Never integrate a previous correction."""

    def __init__(self):
        self.cross_frames = self.power_frames = self.exit_frames = self.inside_frames = 0
        self.reset()

    def clear_output(self):
        self.frame = None
        self.pressure = self.boost = self.pullout = self.lift = self.inside = 0.
        self.projected = None

    def reset(self):
        self.clear_output()
        self.samples = deque(maxlen=100)
        self.position = None
        self.last_dive = self.closing_since = None

    def apply(self, s, nav, g, form, automatic):
        self.clear_output()
        if (not automatic or nav.response != 'Sport' or form.mode == 'trail'
                or nav.maneuver not in ('FINAL', 'ALIGN', 'DROP BACK')
                or abs(nav.slot_age_s) > .001 or abs(s.bank) >= 84.
                or not all(isfinite(v) for v in (
                    s.game, s.bank, s.throttle, s.altitude, s.vy, s.vx, s.vz,
                    nav.leader_kmh, nav.observed_turn_dps, nav.slot_turn_dps,
                    nav.slot_vy_mps, nav.preview_vy_mps, nav.slot_altitude_m,
                    nav.along_error_m, nav.lateral_error_m, nav.slot_age_s,
                    nav.commanded_kmh, nav.capture_correction_kmh))
                or min(nav.leader_kmh / 3.6, hypot(s.vx, s.vz)) < 35.):
            self.reset()
            return nav, g
        if (self.position != form or
                (self.samples and not 0. < s.game - self.samples[-1][0] <= .21)):
            self.reset()
        self.position = form
        self.frame = s.game
        # Project into the assigned side, so one calculation works for both
        # wings. Use leader clearance, including on diagonal custom slots.
        side = copysign(1., form.offset)
        distance = side * (nav.lateral_error_m + form.offset)
        forward = nav.along_error_m - form.aft
        above = s.altitude - nav.slot_altitude_m
        turn = side * nav.observed_turn_dps
        speed = hypot(s.vx, s.vz)
        course = degrees(atan2(s.vx, s.vz))
        path = nav.slot_vy_mps
        self.samples.append((s.game, distance, path, turn, nav.maneuver, course))
        while len(self.samples) > 2 and self.samples[1][0] <= s.game - .60:
            self.samples.popleft()
        start, previous, old_vy, old_turn, stage, old_course = self.samples[0]
        dt = s.game - start
        if dt < .32:
            return nav, g

        # A banked leader can already be rolling level while the follower
        # is still descending. Remember the dive briefly through that exit.
        if min(path, old_vy) < -5. and max(abs(turn), abs(old_turn)) > 1.5:
            self.last_dive = s.game
        recent = self.last_dive is not None and s.game - self.last_dive < 1.6
        if (stage == nav.maneuver and recent and s.vy < -9. and path < 6.
                and 18. < abs(s.bank) < 80. and -220. < above < 25.):
            rise = (path - old_vy) / dt
            lost = path - s.vy
            weight = unit(min((abs(s.bank)-18.)/16., (80.-abs(s.bank))/8.,
                              (25.-above)/25., (-s.vy-9.)/10., (lost-2.)/7.))
            self.pullout = weight * min(9., max(0., .95*rise, .38*(lost-5.)))
            if self.pullout > 0.:
                self.exit_frames += 1
                nav = nav._replace(preview_vy_mps=nav.preview_vy_mps+self.pullout)
                if g and g.time == s.game:
                    g = replace(g, climb=g.climb+.8*self.pullout)

        if (stage != 'FINAL' or nav.maneuver != 'FINAL' or not g or g.time != s.game
                or g.weight < .6 or abs(form.offset) < 60 or abs(above) > 65.):
            self.closing_since = None
            return nav, g
        # Spacing is measured in the rotating leader frame. An aircraft
        # banked away from its side can take several seconds to roll back.
        # Account for a developing reversal and the turn still being flown.
        inward = (previous - distance) / dt
        own_rate = side * ((course - old_course + 180.) % 360. - 180.) / dt
        away = unit((side*s.bank+5.)/30.)
        reversal = unit((turn-old_turn)/dt/4.)
        acceleration = min(8., max(0., radians(turn + 5.*reversal - own_rate)*speed))
        horizon = 3.4 + away*1.5
        self.projected = distance - horizon*inward - .5*horizon**2*acceleration*away
        radius = abs(form.offset)
        margin = min(45., .62*radius)
        nearby = unit((1.18*radius-distance)/25.)
        approach = inward + 2.2*acceleration*away*nearby
        if (0. < distance < min(140., 1.37*radius) and -175. < forward < 65.
                and approach > 2. and self.projected < margin and abs(s.bank) < 78.):
            if self.closing_since is None:
                self.closing_since = s.game
            self.pressure = unit(min((s.game-self.closing_since)/.2, (approach-2.)/5.,
                                     (margin-self.projected)/27., (175.+forward)/25.,
                                     (65.-forward)/20., (65.-abs(above))/20.))
        else:
            self.closing_since = None
        if self.pressure:
            self.cross_frames += 1
            # Limit the extra bank and rate without cutting back a stronger
            # request from the original controller.
            change = self.pressure * min(21., max(0., 78.-side*g.bank))
            rate = self.pressure * min(7., max(0., 23.-side*g.turn))
            g = replace(g, bank=g.bank+side*change, turn=g.turn+side*rate)
            self.lift = self.pressure * unit(min((-side*s.bank-25.)/12.,
                (side*g.turn-7.)/6., (path-s.vy+5.)/7., (16.-above)/12.))

        # On a growing outside arc, request part of the future speed early.
        # Never add it to braking, opposite turn cues or full throttle.
        if (not self.pressure and turn < -1. and s.throttle < .98
                and nav.slot_turn_dps*nav.observed_turn_dps >= 0.
                and abs(nav.capture_correction_kmh) < .1 and path > -8.
                and -110. < nav.along_error_m < 7. and distance > .65*radius
                and abs(nav.lateral_error_m) < 65. and abs(above) < 35.):
            growth = (old_turn - turn) / dt
            future = nav.leader_kmh/3.6 + radians(-turn+min(3., max(0., growth)))*radius
            demand = nav.commanded_kmh/3.6
            weight = unit(min((future-speed-1.)/4., (7.-nav.along_error_m)/10.,
                              (demand-speed+1.)/3., (path+8.)/6., (.98-s.throttle)/.12,
                              (growth+.1)/1.5, (-turn-1.)/2.))
            self.boost = weight * min(4., max(0., future+2.-demand))
            if self.boost > 0.:
                self.power_frames += 1
                nav = nav._replace(commanded_kmh=nav.commanded_kmh+3.6*self.boost)
        if (not self.pressure and radius > 150. and 1.5 < turn < 7.
                and nav.slot_turn_dps*side > 0. and nav.capture_correction_kmh <= .1
                and 0. < nav.along_error_m < 200. and s.throttle < .88):
            # A wide inside station travels much more slowly than its leader.
            # When already slowing through the arc speed, avoid subtracting
            # the full fore/aft correction again. Keep some closure and never
            # ask for more than the actual speed of the rotating position.
            omega = radians(turn)
            leader = nav.leader_kmh/3.6
            pace = hypot(leader-omega*radius, omega*form.aft)
            along = nav.along_error_m
            weight = unit(min((radius-150.)/50., (turn-1.5), 7.-turn, (leader-pace-7.)/4.,
                              along/25., (200.-along)/40., (80.-abs(nav.lateral_error_m))/25.,
                              (30.-abs(above))/10., (8.-abs(path))/4., (.88-s.throttle)/.25,
                              (pace+8.-speed)/5., (75.-abs(s.bank))/12.))
            floor = pace-min(2.5, .02*along)
            self.inside = weight * max(0., min(12., floor-nav.commanded_kmh/3.6))
            if self.inside > 0.:
                self.inside_frames += 1
                nav = nav._replace(commanded_kmh=nav.commanded_kmh+3.6*self.inside)
        return nav, g

    def support_exit(self, h, s, t, taps, Tap):
        """Lengthen only a fresh upward request already made by the planner."""
        if (not self.pullout or self.frame != s.game or not h.fast or not h.following
                or h.link_hold or h.slot_alt != h.alt or h.track_span < .12
                or h.vertical.recovery > 0. or h.request_vy-h.filtered_vy < 5.
                or abs(s.pitch_input) > .055):
            return
        for i, tap in enumerate(taps):
            if tap.axis == 'pitch' and tap.direction == 1:
                extra = unit(self.pullout/5.) * unit((h.request_vy-h.filtered_vy-5.)/11.)
                length = .18 + .28*extra
                if length > tap.seconds and extra > .05:
                    taps[i] = Tap('pitch', 1, length)
                    h.due['pitch'] = max(h.due['pitch'], t+length+.20)
                break
