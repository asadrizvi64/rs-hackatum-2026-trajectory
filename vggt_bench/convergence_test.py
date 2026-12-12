#!/usr/bin/env python3
"""DEVELOPMENT-ONLY: how wrong may the start poses be before the B1/B2 backend stops finding the same solution?

Adds known errors to a classical trajectory, runs the unchanged backend and compares with the undisturbed result.
Needs no ground truth. One row per run in <out>/convergence.csv.

    python vggt_bench/convergence_test.py --db database.db --rec data/seq01 --start v1.txt --reference B2/trajectory_registered.txt --out runs/conv

  independent  a new random error for every frame
  drift        a smooth random error, correlated over about DRIFT_FRAMES frames
  static       every frame starts at the pose of the first frame, so the start carries no motion at all
A level gives the RMS of the position error and the RMS of the rotation angle over the recording.
"""
import argparse
import csv
import sys
import time
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation as R

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import common as C  # noqa: E402
from refine_from_poses import refine, write_outputs  # noqa: E402
from vggt_align import umeyama  # noqa: E402

LEVELS = [(1, 0.1), (5, 0.5), (10, 1), (20, 3), (40, 5)]  # mm, degrees
DRIFT_FRAMES = 60
SAME_SOLUTION_MM = 0.1  # set before the first run


def disturb(T, kind, mm, deg, seed):
    if kind == "static":
        return np.repeat(T[:1], len(T), axis=0)
    g = np.random.default_rng(seed)
    e = g.standard_normal((len(T), 6))
    if kind == "drift":
        e = gaussian_filter1d(e, DRIFT_FRAMES, axis=0, mode="nearest")
        e -= e.mean(0)
    for part, size in ((slice(0, 3), mm / 1000), (slice(3, 6), np.radians(deg))):
        e[:, part] *= size / np.sqrt((e[:, part] ** 2).sum(1).mean())
    out = T.copy()
    out[:, :3, 3] += e[:, :3]
    out[:, :3, :3] = (R.from_rotvec(e[:, 3:]) * R.from_matrix(T[:, :3, :3])).as_matrix()
    return out


def distance(A, B):
    """RMS position and rotation difference after one rigid alignment, over the frames that A has."""
    ok = ~np.isnan(A[:, 0, 0])
    a, b = A[ok], B[ok]
    g, t, _ = umeyama(a[:, :3, 3], b[:, :3, 3], False)
    d = g.apply(a[:, :3, 3]) + t - b[:, :3, 3]
    q = (g * R.from_matrix(a[:, :3, :3])).inv() * R.from_matrix(b[:, :3, :3])
    return 1000 * np.sqrt((d ** 2).sum(1).mean()), np.degrees(np.sqrt((q.magnitude() ** 2).mean())), int(ok.sum())


def main():
    ap = argparse.ArgumentParser()
    for k in ("db", "rec", "start", "reference", "out"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    _, times = C.load_timestamps(a.rec / "timestamps.csv")
    T0, ref = C.load_trajectory(a.start)[1], C.load_trajectory(a.reference)[1]
    a.out.mkdir(parents=True, exist_ok=True)
    table = a.out / "convergence.csv"
    done = {(r["kind"], float(r["level_mm"]), int(r["seed"])) for r in csv.DictReader(table.open())} if table.exists() else set()
    for mm, deg in LEVELS + [(0, 0)]:
        for kind in ("static",) if mm == 0 else ("drift", "independent"):
            if (kind, float(mm), a.seed) in done:
                continue
            T = disturb(T0, kind, mm, deg, a.seed)
            before, t0 = distance(T, T0), time.time()
            row = {"kind": kind, "level_mm": mm, "level_deg": deg, "seed": a.seed, "start_mm": round(before[0], 3), "start_deg": round(before[1], 3)}
            try:
                E, _ = refine(a.db, T, "stereo_first", verbose=False)
                write_outputs(a.out / f"{kind}_{mm}mm_{a.seed}", times, E)
                d = distance(E, ref)
                row |= {"status": "ok", "registered": d[2], "end_mm": round(d[0], 4), "end_deg": round(d[1], 4), "same_solution": d[2] == len(times) and d[0] < SAME_SOLUTION_MM}
            except Exception as err:  # a failed run is a result here
                row |= {"status": f"failed: {type(err).__name__}", "registered": 0, "end_mm": "", "end_deg": "", "same_solution": False}
            row["runtime_s"] = round(time.time() - t0, 1)
            new = not table.exists()
            with table.open("a", newline="") as f:
                w = csv.DictWriter(f, list(row), lineterminator="\n")
                if new:
                    w.writeheader()
                w.writerow(row)
            print(row, flush=True)


if __name__ == "__main__":
    main()
