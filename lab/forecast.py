"""Compare no change, linear and neural one-second turn forecasts, by flight date.

Requires NumPy, pandas and scikit-learn only in the offline lab. No model file
or additional dependencies are needed by the game launcher.
"""

import argparse
from pathlib import Path

import numpy as np
from records import flights, segments
from sklearn.neural_network import MLPRegressor
import json

WINDOWS = (0.16, 0.36, 0.78, 1.4)


def samples(runs, history):
    for name, data in flights(runs, history, audit=True):
        for d in segments(data):
            t = d.game.to_numpy()
            course = np.unwrap(d.leader_course_deg, period=360.0)
            # Only regress on past course, never recorded aircraft input.
            features = [(course - np.interp(t - k, t, course)) / k for k in WINDOWS]
            target = np.interp(t + 1.0, t, course) - course
            # Same margins as the exploratory multi-horizon fit.
            use = (t >= t[0] + 1.4) & (t <= t[-1] - 1.6)
            if use.any():
                yield np.column_stack(
                    [np.full(len(t), int(name[:8])), d.observed_turn_dps, *features, target]
                )[use]


def fit(data, cutoff):
    rows = data[data[:, 0] <= cutoff]
    if not len(rows):
        raise ValueError("No training flights in selected dates.")
    x, y = rows[:, 2:-1], rows[:, -1]
    weights = np.linalg.lstsq(x, y, rcond=None)[0]
    model = MLPRegressor(
        hidden_layer_sizes=(12,),
        activation="tanh",
        alpha=0.15,
        batch_size=512,
        random_state=73,
        max_iter=150,
        tol=1e-5,
    )
    # Mirror every training sample so left and right receive the same weight.
    normalized = np.clip(x / 8.0, -4.0, 4.0)
    model.fit(np.r_[normalized, -normalized], np.r_[y, -y] / 8.0)
    return weights, model


def report(data, cutoff, weights, model):
    print(f"Training windows: {(data[:, 0] <= cutoff).sum():,}")
    print("Linear coefficients:", weights)
    for day in sorted(set(data[:, 0])):
        if day <= cutoff:
            continue
        rows = data[data[:, 0] == day]
        rate, x, y = rows[:, 1], rows[:, 2:-1], rows[:, -1]
        scaled = np.clip(x / 8.0, -4.0, 4.0)
        neural = (model.predict(scaled) - model.predict(-scaled)) * 4.0
        for name, pred in [("observed", rate), ("linear", x @ weights), ("neural", neural)]:
            # The live controller allows at most 3°/s departure from observed.
            error = rate + np.clip(pred - rate, -3.0, 3.0) - y
            print(
                f"{int(day)} {len(y):6} {name:9}  "
                f"RMSE {np.sqrt(np.mean(error**2)):.3f} deg, "
                f"MAE {np.mean(np.abs(error)):.3f} deg"
            )


def export(path, model):
    # The difference between opposite directions cancels the output bias.
    rows = [
        [*inputs, bias, output]
        for inputs, bias, output in zip(
            model.coefs_[0].T, model.intercepts_[0], model.coefs_[1][:, 0]
        )
    ]
    with path.open("x", encoding="ascii", newline="\n") as file:
        file.write(
            "[\n  " + ",\n  ".join(json.dumps(row, allow_nan=False) for row in rows) + "\n]\n"
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runs", nargs="*", type=Path)
    p.add_argument("--history", action="store_true")
    p.add_argument("--cutoff", type=int, default=20261225)
    p.add_argument("--export", type=Path, help="Write weights to a new JSON file")
    args = p.parse_args()
    windows = sorted(samples(args.runs, args.history), key=lambda w: w[0, 0])
    if not windows:
        p.error("No eligible formation recordings found.")
    data = np.concatenate(windows)
    weights, model = fit(data, args.cutoff)
    report(data, args.cutoff, weights, model)
    if args.export:
        export(args.export, model)
