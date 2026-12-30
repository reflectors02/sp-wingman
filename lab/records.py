"""Read local recordings and, optionally, the archived flights in this repository.

For development only. No accounts, HTML, pickle files or old Python code are
loaded. The historical CSVs are streamed from Git, never restored into the app.
"""

import io
from pathlib import Path
import re
import subprocess

import numpy as np
import pandas as pd


def files(runs, history=False):
    """Yield each live CSV once. Prefer a local recording to its archived copy."""
    seen = set()
    for folder in runs:
        if not folder.is_dir():
            raise ValueError(f"No run folder at {folder}")
        for path in sorted(folder.rglob("live-*.csv")):
            if path.name not in seen:
                seen.add(path.name)
                yield path.name, path
    if not history:
        return
    git = ["git", "-C", str(Path(__file__).resolve().parents[1])]
    paths = (
        subprocess.check_output(
            git
            + [
                "log",
                "f6dbccd",
                "--format=",
                "--raw",
                "--no-abbrev",
                "--no-renames",
                "--diff-filter=A",
                "--",
                "*.csv",
            ]
        )
        .decode()
        .splitlines()
    )
    for line in sorted(paths, key=lambda row: Path(row.split("\t")[-1]).name):
        if not line.startswith(":"):
            continue
        info, name = line.split("\t", 1)
        name = Path(name).name
        if name.startswith("live-") and name not in seen:
            seen.add(name)
            yield (
                name,
                io.BytesIO(subprocess.check_output(git + ["cat-file", "blob", info.split()[3]])),
            )


def flights(runs, history=False, *, audit=False):
    n_files = n_rows = n_full = n_inputs = n_confirmed = n_empty = n_aux = 0
    for name, path in files(runs, history):
        if not re.fullmatch(r"live-\d{8}-\d{6}-\d{6}\.csv", name):
            if audit and name.endswith("-inputs.csv"):
                events = pd.read_csv(path, low_memory=False)
                n_inputs += len(events)
                n_confirmed += (events.result == "confirmed").sum()
            elif audit:
                n_aux += 1
            continue
        data = pd.read_csv(path, low_memory=False)
        n_files += 1
        n_rows += len(data)
        if data.empty:
            n_empty += 1
            continue
        if not {
            "formation",
            "phase",
            "leader_course_deg",
            "slot_error_m",
            "leader_altitude_m",
            "response",
        } <= set(data.columns):
            continue
        n_full += 1
        yield name[5:-4], data
    if audit:
        print(
            f"{n_files} live logs, {n_rows:,} rows ({n_empty} empty), "
            f"{n_full} with formation telemetry, {n_aux} auxiliary files"
        )
        print(f"{n_confirmed:,} of {n_inputs:,} logged input results confirmed")


def segments(data):
    """Contiguous Sport flight only. Keep the difficult rejoin samples."""
    valid = (
        data.phase.isin(["JOINING", "IN FORMATION", "REJOINING", "REPOSITIONING"])
        & data.response.eq("Sport")
        & data.speed.between(45, 185)
        & data.leader_kmh.between(45 * 3.6, 185 * 3.6)
        & np.isfinite(
            data[
                [
                    "game",
                    "leader_course_deg",
                    "leader_x",
                    "leader_z",
                    "leader_altitude_m",
                    "bank",
                    "throttle",
                ]
            ]
        ).all(axis=1)
    )
    dt = data.game.diff()
    distance = np.hypot(data.leader_x.diff(), data.leader_z.diff())
    continuous = (
        dt.between(0.01, 0.15)
        & (distance <= 1.32 * dt * np.maximum(data.leader_kmh, data.leader_kmh.shift()) / 3.6 + 0.4)
        & (np.abs((data.leader_course_deg.diff() + 180) % 360 - 180) < 9)
        & (data.speed.diff().abs() < 6)
        & (data.leader_altitude_m.diff().abs() < 18)
    )
    groups = (~valid | ~continuous).cumsum()
    for _, df in data[valid].groupby(groups[valid]):
        if len(df) >= 60 and df.game.iloc[-1] - df.game.iloc[0] >= 3.0:
            yield df.reset_index(drop=True)
