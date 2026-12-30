"""Pipe paired frames through the same guidance as Sport without touching keys.

The illustrative adapter expects [forward, right, up] in cm and cm/s. Replace
the Coordinates mapping and the JSON reader with your game's verified feed.
"""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Wingman" / "app"))
from game_adapter import Coordinates, FormationAdapter, Station  # noqa: E402

AXES = Coordinates(east=2, north=1, up=3, metres_per_unit=0.01, mps_per_velocity_unit=0.01)


def demo():
    # A wingman starts 8 m behind and 2 m to the right of its requested slot.
    for i in range(51):
        yield dict(
            time_s=0.04 * i,
            leader=[[400 * i, 0, 90000], [10000, 0, 0]],
            wingman=[[400 * i - 800, 10200, 90000], [10000, 0, 0]],
            station=dict(right=100),
        )
    yield dict(reset=True)


def commands(frames):
    adapter = FormationAdapter(AXES)
    for row in frames:
        if row.get("reset"):
            adapter.reset()
            yield None
            continue
        own_pos, own_vel = row["wingman"]
        lead_pos, lead_vel = row["leader"]
        request = adapter.sample(
            row["time_s"], own_pos, own_vel, lead_pos, lead_vel, Station(**row["station"])
        )
        yield asdict(request) if request else None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Use built-in synthetic frames instead of JSON lines on stdin.",
    )
    opts = parser.parse_args()
    source = demo() if opts.demo else (json.loads(line) for line in sys.stdin)
    try:
        for command in commands(source):
            print(json.dumps(command, allow_nan=False), flush=True)
    except (TypeError, ValueError, KeyError, AttributeError) as exc:
        print("null", flush=True)
        raise SystemExit(f"Invalid feed. Release controls. {exc}")
