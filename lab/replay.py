"""Compare two controllers using recorded leader tracks and a simulated wingman.

Run after CHECK. Uses no game, sockets, keyboard, browser or account data.
The plant is a reduced-order approximation of the Hellcat, NOT SP2 physics.
"""

import argparse
import inspect
import math
from collections import deque
from dataclasses import dataclass
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from records import flights, segments

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "Wingman" / "controller" / "follower.py").is_file():
    raise SystemExit("Run Wingman/CHECK.cmd once to install a controller before replaying flights.")
sys.path[:0] = [str(ROOT / "Wingman" / "app"), str(ROOT / "Wingman" / "controller")]
from follower import Follower, Observation  # noqa: E402
from formation import Formation  # noqa: E402
from hold import Frame, Hold, HELLCAT  # noqa: E402
import tight  # noqa: E402
from turn_forecast import linear  # noqa: E402

DT = 0.04


def clamp(value, limit):
    return max(-limit, min(limit, value))


class Plant:
    """Fixed-step, coordinated-flight approximation, using *measured* axis lag.

    Rounded coefficients from a lag regression on the Dec 24–25 recordings.
    Input histories were regressed on bank rate and normal acceleration
    normalized by speed squared. Positive pitch means pull. Drag is a fit
    to specific energy change, conditioned on speed, throttle and load.
    """

    pitch_filter = (
        -1.5,
        -2.9,
        1.3,
        4.2,
        3.2,
        3.3,
        3.0,
        2.3,
        2.2,
        1.6,
        1.4,
        1.1,
        0.7,
        1.2,
        0.6,
        0.1,
    )
    roll_filter = (-1.6, 8.3, 6.6, 3.9, 1.6, 1.5, 1.1, 0.6, 0.35, 0.2)

    def __init__(self, frame, response):
        self.s = frame
        self.roll_gain, self.lift_gain, self.drag = response[:3]
        self.delay = response[3] if len(response) > 3 else 0
        self.lagged = deque([(0.0, 0.0, 0.0)] * self.delay)
        self.course = math.atan2(frame.vx, frame.vz)
        self.pitch = -frame.pitch_input
        self.roll = frame.roll_input
        self.thrust = 0.0
        self.rolls = deque([self.roll] * len(self.roll_filter), maxlen=len(self.roll_filter))
        self.pitches = deque([self.pitch] * len(self.pitch_filter), maxlen=len(self.pitch_filter))
        self.keys = {}
        self.count = 0

    def axis(self, axis, now, value):
        release, direction, _ = self.keys.get(axis, (0, 0, 0))
        # A partial frame is pressed first and then spring-centred. The
        # input ramps in about 200 ms and takes as long to return.
        on = min(DT, max(0.0, release - now))
        value = clamp(value + 5.0 * direction * on, 1.0)
        return value - clamp(value, 5.0 * (DT - on))

    def step(self, now):
        s = self.s
        self.roll = self.axis("roll", now, self.roll)
        self.pitch = self.axis("pitch", now, self.pitch)
        thrust = self.axis("throttle", now, self.thrust)
        self.lagged.append((self.roll, self.pitch, 0.5 * (thrust + self.thrust)))
        applied_roll, applied_pitch, applied_thrust = self.lagged.popleft()
        throttle = min(1.0, max(0.0, s.throttle + 0.66 * applied_thrust * DT))
        self.thrust = thrust
        return self.integrate(now, applied_roll, applied_pitch, throttle)

    def integrate(self, now, applied_roll, applied_pitch, throttle):
        """Step with either simulated key response or measured game axes."""
        s = self.s
        self.rolls.appendleft(applied_roll)
        self.pitches.appendleft(applied_pitch)
        speed = s.speed
        ratio = speed / 100.0
        roll_rate = (
            self.roll_gain * ratio**2 * sum(x * y for x, y in zip(self.rolls, self.roll_filter))
        )
        # Approximately 5 m/s² of neutral lift across the usual speed band.
        normal = (
            5.15
            + 3.0 * max(0.0, ratio - 1.0)
            + ratio**2
            * self.lift_gain
            * sum(x * y for x, y in zip(self.pitch_filter, self.pitches))
        )
        accel = (
            -1.09
            + 1.75 * throttle
            - 0.17 * throttle**2
            - (0.93 + 0.63 * throttle) * (ratio - 1.0)
            - 1.42 * (ratio - 1.0) ** 2
            - 0.085 * (normal / 10.0) ** 2
            + 0.085 * s.altitude / 1000.0
            + self.drag
            - 9.81 * s.vy / speed
        )
        v = max(15.0, speed + accel * DT)
        bank = clamp(s.bank - roll_rate * DT, 89.0)
        angle = math.radians(0.5 * (s.bank + bank))
        gamma = math.asin(clamp(s.vy / speed, 1.0))
        turn = -math.sin(angle) * normal / max(15.0, speed * math.cos(gamma))
        bank -= math.degrees(turn * DT) * math.sin(gamma)
        gamma += (normal * math.cos(angle) - 9.81 * math.cos(gamma)) * DT / speed
        gamma = clamp(gamma, 1.35)
        self.course += turn * DT
        vx, vy, vz = (
            v * math.cos(gamma) * math.sin(self.course),
            v * math.sin(gamma),
            v * math.cos(gamma) * math.cos(self.course),
        )
        x, y, z = (
            s.x + DT * 0.5 * (vx + s.vx),
            s.y + DT * 0.5 * (vy + s.vy),
            s.z + DT * 0.5 * (vz + s.vz),
        )
        alpha = 0.225 * normal / ratio**2
        self.s = Frame(
            s.seq + 1,
            now + DT,
            x,
            y,
            z,
            vx,
            vy,
            vz,
            y,
            math.degrees(gamma) + alpha * math.cos(angle),
            bank,
            (math.degrees(self.course) - alpha * math.sin(angle)) % 360.0,
            throttle,
            -applied_pitch,
            applied_roll,
            0.0,
        )
        return self.s

    def commands(self, hold, frame, now):
        self.keys = {k: v for k, v in self.keys.items() if v[0] > now + 1e-8}
        taps = hold.commands(frame, now, self.keys)
        # Model the SP2 pilot's early releases. Assume each key confirmed.
        for k, (_, sign, long) in tuple(self.keys.items()):
            keep = hold.keep_pitch(sign) if k == "pitch" else sign * hold.roll_demand > 0.0
            if long and not keep:
                del self.keys[k]
                if k == "roll":
                    hold.roll_response.direction = 0
                hold.due[k] = min(hold.due[k], now + (0.2 if k == "pitch" else 0.16))
        for tap in taps:
            assert tap.axis not in self.keys
            self.keys[tap.axis] = (
                now + tap.seconds,
                tap.direction,
                tap.axis != "throttle" and tap.seconds > 0.18,
            )
            self.count += 1


@dataclass
class Episode:
    name: str
    form: tuple
    lift: int
    frame: Frame
    history: list
    track: list
    category: str


def episode(name, d, start, end):
    r = d.iloc[start]
    game = d.game.to_numpy() - r.game
    grid = np.arange(-min(120, int(-game[0] / DT)), int(game[end] / DT) + 1) * DT
    course = np.unwrap(d.leader_course_deg, period=360.0)
    cols = [
        np.interp(grid, game, col)
        for col in (d.leader_x, d.leader_z, d.leader_altitude_m, course, d.leader_kmh / 3.6)
    ]
    if "mac_vy_mps" in d and d.mac_vy_mps.notna().all():
        vertical = np.interp(grid, game, d.mac_vy_mps)
    else:
        vertical = np.r_[0.0, np.diff(cols[2]) / DT]
    route = [Observation(*args) for args in zip(grid, *cols, vertical)]
    n = np.searchsorted(grid, 0.0)
    history = []
    distance = 0.0
    prev = route[0]
    for o in route[: n + 1]:
        distance += math.hypot(o.x - prev.x, o.z - prev.z)
        history.append((distance, o))
        prev = o
    form = (r.formation, int(r.spacing_m))
    if r.formation == "custom":
        a = math.radians(r.leader_course_deg)
        x, z = r.slot_x - r.leader_x, r.slot_z - r.leader_z
        form += (
            round(x * math.cos(a) - z * math.sin(a)),
            round(-x * math.sin(a) - z * math.cos(a)),
        )
    lift = 0 if r.formation == "trail" else round(r.slot_altitude_m - r.leader_altitude_m)
    frame = Frame(
        0,
        0.0,
        r.x,
        r.altitude,
        r.z,
        r.vx,
        r.vy,
        r.vz,
        r.altitude,
        r.pitch,
        r.bank,
        r.heading,
        r.throttle,
        r.pitch_input,
        r.roll_input,
        r.yaw_input,
    )
    change = np.abs(cols[3][n + 25 :] - cols[3][n:-25]).max()
    category = "sharp" if change >= 6 else "gentle" if change >= 1.5 else "steady"
    return Episode(
        name + "@" + str(round(r.elapsed_s)), form, lift, frame, history, route[n + 1 :], category
    )


def episodes(runs, history, seconds=45.0, days=None):
    for name, data in flights(runs, history):
        if days and name[6:8] not in days:
            continue
        for d in segments(data):
            t = d.game.to_numpy()
            ok = (d.phase.eq("IN FORMATION") & d.maneuver.eq("FINAL")).to_numpy()
            change = d.formation.ne(d.formation.shift()) | d.spacing_m.ne(d.spacing_m.shift())
            if "custom" in set(d.formation):
                a = np.radians(d.leader_course_deg)
                right = (
                    (d.slot_x - d.leader_x) * np.cos(a) - (d.slot_z - d.leader_z) * np.sin(a)
                ).round()
                aft = (
                    -(d.slot_x - d.leader_x) * np.sin(a) - (d.slot_z - d.leader_z) * np.cos(a)
                ).round()
                change |= d.formation.eq("custom") & (right.diff().ne(0) | aft.diff().ne(0))
            lift = (d.slot_altitude_m - d.leader_altitude_m).round()
            change |= d.formation.ne("trail") & lift.diff().ne(0)
            switches = np.flatnonzero(change)
            lower = t[0] + 3.5
            for i in np.flatnonzero(ok):
                if t[i] < lower:
                    continue
                following = switches[switches > i]
                end = min(
                    int(np.searchsorted(t, t[i] + seconds)),
                    len(t) - 1,
                    following[0] - 1 if len(following) else len(t) - 1,
                )
                lower = t[end] + DT
                if t[end] - t[i] >= 12.0:
                    yield episode(name, d, i, end)


def simulate(case, classes, response=(1.0, 1.0, 0.0), trace=None):
    aircraft = Plant(case.frame, response)
    route = classes[0].from_track(200, case.frame, HELLCAT, case.history)
    route.form = Formation(*case.form)
    route.fast = True
    h = classes[1](case.frame)
    h.turn_route = route
    h.following = h.fast = True
    options = {"lift_m": case.lift} if case.lift else {}
    results = []
    for i, obs in enumerate(case.track):
        t = (i + 1) * DT
        frame = aircraft.step(t - DT)
        nav = route.step(frame, obs, **options)
        h.slot_alt = nav.slot_altitude_m
        h.alt = h.slot_alt + route.height_offset
        h.slot_vy = nav.slot_vy_mps
        h.preview_vy = nav.preview_vy_mps
        h.hdg = nav.steer_heading_deg
        h.turn_rate = nav.slot_turn_dps
        h.slot_course_deg = nav.slot_course_deg if nav.maneuver == "FINAL" else None
        h.mac_rate = nav.observed_turn_dps
        h.spd = nav.commanded_kmh / 3.6
        aircraft.commands(h, frame, t)
        route.history.append(nav)
        results.append(
            (
                nav.slot_error_m,
                abs(nav.along_error_m),
                abs(nav.lateral_error_m),
                abs(frame.altitude - h.slot_alt),
                nav.separation_m,
                math.hypot(nav.separation_m, frame.altitude - obs.altitude),
            )
        )
        if trace is not None:
            trace.append(
                dict(
                    t=t,
                    **vars(frame),
                    **nav._asdict(),
                    goal=h.request_bank,
                    turn=h.track_rate,
                    gain=h.roll_response.gain,
                )
            )
    errors = np.array(results)
    gap = errors[:, 0]
    return dict(
        name=case.name,
        form=case.form[0],
        category=case.category,
        N=len(gap),
        mean=gap.mean(),
        p95=np.percentile(gap, 95),
        peak=max(gap),
        within10=np.mean(gap <= 10),
        within25=np.mean(gap <= 25),
        along=errors[:, 1].mean(),
        cross=errors[:, 2].mean(),
        height=errors[:, 3].mean(),
        nearest=errors[:, 4].min(),
        nearest_3d=errors[:, 5].min(),
        taps=aircraft.count,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runs", nargs="*", type=Path)
    p.add_argument("--history", action="store_true")
    p.add_argument("--days", nargs="+")
    p.add_argument("--seconds", type=float, default=45.0)
    p.add_argument("--output", type=Path)
    p.add_argument("--stress", action="store_true")
    p.add_argument("--linear", action="store_true", help="Also evaluate the linear fallback")
    args = p.parse_args()
    cases = list(episodes(args.runs, args.history, args.seconds, args.days))
    if not cases:
        p.error("No eligible episodes found.")
    if "lift_m" not in inspect.signature(Follower.step).parameters:
        compatible = [case for case in cases if not case.lift and case.form[0] != "custom"]
        print(f"Standard controller. Excluding {len(cases) - len(compatible)} map/height cases.")
        cases = compatible
        if not cases:
            p.error("No compatible episodes found.")
    configs = [(1.0, 1.0, 0.0)]
    if args.stress:
        configs.extend([(0.8, 0.9, -0.2), (1.2, 1.1, 0.2), (1.0, 1.0, 0.0, 1)])
    rows = []
    versions = [("3.6", False, None), ("3.7", True, tight.FORECAST)]
    if args.linear:
        versions.append(("linear", True, linear))
    print(f"{len(cases)} matched episodes. Turn forecast: {tight.FORECAST.__name__}", flush=True)
    for response in configs:
        for name, variant, model in versions:
            cls = (
                tight.PrecisionFollower(Follower, precision=variant, predictor=model),
                tight.PrecisionHold(Hold, precision=variant),
            )
            for case in cases:
                result = simulate(case, cls, response)
                rows.append(dict(version=name, response=str(response), **result))
            print(f"Completed {name} at {response}", flush=True)
    table = pd.DataFrame(rows)
    if args.output:
        table.to_csv(args.output, index=False)
    print(
        table.groupby(["response", "version"])[
            ["N", "mean", "p95", "peak", "within10", "within25", "height", "taps"]
        ]
        .mean()
        .round(3)
        .to_string()
    )


if __name__ == "__main__":
    main()
