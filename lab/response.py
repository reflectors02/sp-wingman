"""Check the replay aircraft against real motion using recorded control axes.

This estimates local integration error, separately from the keyboard model,
the leader forecast, the steering logic and the simulated formation errors.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from records import flights, segments
from replay import DT, Frame, Plant


def compare(day, d, seconds):
    # Use non-overlapping forecast intervals. History for the filters is causal.
    t = d.game.to_numpy()
    steps = round(seconds / DT)
    grid = np.arange(int((t[-1] - t[0]) / DT) + 1) * DT + t[0]
    columns = list(Frame.__annotations__)[2:]
    values = {k: np.interp(grid, t, d[k]) for k in columns + ["speed"]}
    # Heading wraps, but the plant derives course from velocity.
    points = np.array([values[k] for k in ("x", "altitude", "z")]).T
    warmup = max(len(Plant.pitch_filter), len(Plant.roll_filter))
    for i in range(warmup, len(grid) - steps, steps):
        start = Frame(i, 0.0, *(values[k][i] for k in columns))
        plane = Plant(start, (1.0, 1.0, 0.0))
        for j in range(i - warmup + 1, i + 1):
            plane.rolls.appendleft(values["roll_input"][j])
            plane.pitches.appendleft(-values["pitch_input"][j])
        for j in range(i + 1, i + steps + 1):
            s = plane.integrate(
                (j - i - 1) * DT,
                values["roll_input"][j],
                -values["pitch_input"][j],
                values["throttle"][j],
            )
        observed = points[i + steps]
        straight = points[i] + np.array([start.vx, start.vy, start.vz]) * steps * DT
        yield {
            "date": day,
            "constant_velocity_m": np.linalg.norm(straight - observed),
            "model_m": np.linalg.norm([s.x, s.altitude, s.z] - observed),
            "height_m": abs(s.altitude - observed[1]),
            "speed_mps": abs(s.speed - values["speed"][i + steps]),
            "bank_deg": abs((s.bank - values["bank"][i + steps] + 180) % 360 - 180),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="*", type=Path)
    parser.add_argument("--history", action="store_true")
    parser.add_argument("--seconds", type=int, choices=(1, 2, 3, 5), default=1)
    args = parser.parse_args()
    results = pd.DataFrame(
        row
        for name, data in flights(args.runs, args.history)
        for d in segments(data)
        for row in compare(name[:8], d, args.seconds)
    )
    if results.empty:
        parser.error("No eligible flight intervals found.")
    by_day = results.groupby("date")
    report = by_day.mean()
    report.insert(0, "N", by_day.size())
    report["p95_model_m"] = by_day.model_m.quantile(0.95)
    print(f"Mean absolute errors at {args.seconds} s with measured axes and throttle")
    print(report.round(3).to_string())


if __name__ == "__main__":
    main()
