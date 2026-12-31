"""Bounded one-second turn prediction. No ML runtime, pickle or network I/O."""

import json
from math import isfinite, tanh
from pathlib import Path

WINDOWS = (0.16, 0.36, 0.78, 1.4)
LINEAR = (0.3717, 0.3325, -0.0805, 0.2497)


def linear(rates):
    return sum(w * r for w, r in zip(LINEAR, rates))


def load_model(path=Path(__file__).with_name("turn_weights.json")):
    """Validate a 4 → 12 → 1 tanh network once. Fall back to a linear fit."""
    try:
        if path.stat().st_size > 8192:
            return linear
        rows = json.loads(path.read_text(encoding="ascii"))
        if not isinstance(rows, list) or len(rows) != 12:
            return linear
        for row in rows:
            if (
                not isinstance(row, list)
                or len(row) != 6
                or any(type(x) not in (int, float) or not isfinite(x) or abs(x) > 50.0 for x in row)
            ):
                return linear
    except (OSError, ValueError, OverflowError, RecursionError):
        return linear

    def neural(rates):
        a, b, c, d = (max(-4.0, min(4.0, rate / 8.0)) for rate in rates)
        total = 0.0
        # Odd symmetry gives mirrored turns equal and opposite forecasts.
        for w, x, y, z, bias, out in rows:
            dot = w * a + x * b + y * c + z * d
            total += 4.0 * out * (tanh(bias + dot) - tanh(bias - dot))
        return total

    return neural
