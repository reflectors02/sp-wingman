"""Translate guidance to bounded SP2 inputs. Only the existing pilot sends keys."""

from math import cos, hypot, radians, sin, sqrt
from formation_core import clamp


def replace_axis(taps, tap):
    taps[:] = [k for k in taps if k.axis != tap.axis]
    if tap.seconds:
        taps.append(tap)


class SportServo:
    def __init__(self):
        self.reset()

    def reset(self):
        self.pitch = self.keep = self.roll_sign = 0
        self.climbing = False
        self.active = False

    def apply(self, h, s, t, dt, g, due, blocked, taps, Tap):
        self.active = False
        self.keep = 0
        if "pitch" not in blocked:
            self.pitch = 0
            self.climbing = False
        if "roll" not in blocked:
            self.roll_sign = 0
        if (
            not g
            or g.time != s.game
            or not 0.0 < dt <= 0.21
            or not h.fast
            or not h.following
            or h.link_hold
            or h.slot_course_deg is None
            or h.slot_alt != h.alt
            or h.track_span < 0.12
            or h.vertical.recovery > 0.0
            or abs(s.bank) >= 87.0
        ):
            if self.roll_sign:
                h.roll_demand = 0.0
            return
        # When the leader turns hard into a climb, both errors can require
        # the same key. Extend only a pull the original controller issued.
        # The pilot must still confirm and renew it on each fresh packet.
        climbing = (
            h.slot_vy > 15.0
            and g.above < 3.0
            and g.climb - h.filtered_vy > 13.0
            and abs(s.bank) < 75.0
            and abs(h.mac_rate) > 6.0
            and h.mac_rate * h.turn_rate > 0.0
            and h.mac_rate * h.course_error > 0.0
            and h.track_rate * h.mac_rate < 0.85 * h.mac_rate**2
        )
        if climbing:
            self.keep = 1
            for i, key in enumerate(taps):
                if key.axis == "pitch" and key.direction > 0:
                    length = min(1.3, 0.3 + 0.03 * (g.climb - h.filtered_vy))
                    if length > key.seconds:
                        taps[i] = Tap("pitch", 1, length)
                        self.climbing = True
                        self.pitch = 1
                        h.coord.own = 0
                        h.due["pitch"] = t + length + 0.2
        if h.recovering_height:
            self.active = self.climbing
            if self.roll_sign:
                h.roll_demand = 0.0
            return
        self.active = True
        self.trail_power(h, s, t, g, due, blocked, taps)
        self.roll(h, s, t, g, due, blocked, taps, Tap)
        if not climbing and not self.climbing:
            self.lift(h, s, t, g, due, blocked, taps, Tap)

    @staticmethod
    def trail_power(h, s, t, g, due, blocked, taps):
        # In a steepening dive the leader loses horizontal speed first.
        # Cutting power now can leave us far behind at the pullout. Only
        # defer an existing cut. Never add throttle or veto close braking.
        if (
            "throttle" in blocked
            or t < due["throttle"]
            or s.throttle >= 0.88
            or not any(k.axis == "throttle" and k.direction < 0 for k in taps)
        ):
            return
        form = getattr(h.turn_route, "form", None)
        if (
            not form
            or form.mode != "trail"
            or h.preview_vy >= -10.0
            or h.preview_vy - s.vy >= -5.0
            or abs(g.turn) >= 3.0
            or abs(h.mac_rate) >= 3.0
            or abs(s.bank) >= 30.0
            or g.weight <= 0.8
            or abs(g.cross) >= 30.0
        ):
            return
        leader = h.turn_route.path[-1][1]
        closing = max(0.0, hypot(s.vx, s.vz) - leader.speed)
        if g.along + 1.5 * closing < min(60.0, 0.30 * form.spacing) and (
            g.along < 0.46 * form.spacing - 15.0
        ):
            taps[:] = [k for k in taps if k.axis != "throttle"]
            h.due["throttle"] = due["throttle"]

    def roll(self, h, s, t, g, due, blocked, taps, Tap):
        # A full game axis initially needs time to ramp, then keeps moving
        # after release. Account for that travel before asking for more.
        requested = -h.request_bank
        target = requested + g.weight * clamp(g.bank - requested, 35.0)
        demand = target + s.bank - 0.21 * h.roll_rate
        h.request_bank = -target
        h.roll_demand = demand
        if "roll" in blocked or t < due["roll"] or abs(s.roll_input) > 0.055:
            return
        h.coord.entry = 0
        h.roll_response.direction = 0
        h.due["roll"] = due["roll"]
        sign = 1 if demand > 0 else -1
        length = 0.0
        if abs(demand) > 2.05:
            gain = h.roll_response.gain
            if len(h.roll_response.samples) >= 2 and gain < 85.0:
                gain = min(gain, max(18.0, h.turn_route.rollout.gain))
            effort = abs(demand) / gain
            length = min(1.20, max(0.042, 0.92 * max(sqrt(effort / 5.0), effort)))
            # Short pulses can carry the aircraft past level, prompting
            # another pulse in the opposite direction at the next release.
            assist = getattr(getattr(h, "turn_route", None), "assist", None)
            if assist and assist.frame == s.game and assist.settle and abs(demand) < 6.:
                fade = assist.settle * min(1., (6. - abs(demand)) / 2.)
                length = max(.042, length * (1. - .28 * fade))
            self.roll_sign = sign
            h.roll_response.start(s, h.roll_rate, sign, length)
            h.due["roll"] = t + length + 0.16
        replace_axis(taps, Tap("roll", sign, length))

    def lift(self, h, s, t, g, due, blocked, taps, Tap):
        if g.weight < 0.65 or abs(g.above) > 75.0:
            return
        bank = radians(-s.bank)
        speed = hypot(s.vx, s.vz)
        lateral = speed * radians(g.turn)
        up = 9.81 + 1.35 * (g.climb - h.filtered_vy)
        # Command the component of the desired acceleration aligned with
        # lift now, not lift at the eventual target bank.
        desired = lateral * sin(bank) + up * cos(bank)
        assist = getattr(getattr(h, "turn_route", None), "assist", None)
        fresh = assist and assist.frame == s.game
        if s.bank * g.turn < 0.0 and abs(g.turn) > 4.0 and abs(s.bank) < 55.0:
            limit = max(5.0, up / max(0.60, cos(bank)))
            if fresh:
                limit += 8.0 * assist.lift
            desired = min(desired, limit)
        if abs(s.bank) > 50.0 and s.bank * g.turn < 0.0:
            desired = max(desired, 0.90 * abs(lateral))
        gain = 22.0 * (max(65.0, min(145.0, s.speed)) / 100.0) ** 2
        duty = (desired - 5.15) / gain
        if "pitch" in blocked:
            if self.pitch and duty * self.pitch > 0.06:
                self.keep = self.pitch
            return
        if t < due["pitch"] or abs(s.pitch_input) > 0.055:
            return
        h.coord.own = 0
        h.due["pitch"] = due["pitch"]
        sign = 1 if duty > 0.0 else -1
        length = 0.0
        if abs(duty) > 0.035:
            # Triangular axis for short taps, trapezoidal for sustained pulls.
            # Once nearly level after an outside turn, distribute the
            # same small upward effort over shorter pulses. Preserve the
            # minimum release interval and all urgent height corrections.
            interval = 0.44
            if fresh and sign > 0 and abs(g.climb - h.filtered_vy) < 5.:
                interval -= 0.08 * assist.settle
            effort = min(0.87, abs(duty))
            length = min(1.2, max(0.045, sqrt(effort * interval / 5.0), 0.20 * effort / (1.0 - effort)))
            if sign < 0:
                # A straight dive can use more W. In a bank this same input
                # unloads the turn, so keep it short and re-evaluate.
                straight = abs(g.turn) < 3.0 and abs(s.bank) < 30.0
                length = min(0.27 if straight else 0.145, length)
            h.due["pitch"] = t + max(interval, length + 0.20)
            h.pitch_demand = desired - 5.15
            self.pitch = self.keep = sign
        replace_axis(taps, Tap("pitch", sign, length))
