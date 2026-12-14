#!/usr/bin/env python3
"""The four warnings of docs/HIDDEN_SEQ11_20.md for finished B3 runs. Never opens a reference path.

    python vggt_bench/no_reference_checks.py --runs runs/hidden --data data --seqs seq11 seq12 --out results/hidden/checks

Gyroscope: calibrated against the B3 rotations of the same recording (bias, 3x3 matrix, time offset, as in gyro_rotation.py).
The step is the rotation from one frame to the next, images against gyroscope.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import common as C  # noqa: E402
import evaluate as E  # noqa: E402
import gyro_rotation as G  # noqa: E402
from make_submission import validate  # noqa: E402

LIMIT = dict(missing_frames=0, b3_c0_mm=2.0, weakest_frame=170, gyro_step_deg=0.5)


def gyro_steps(rec, t, T):
    a = np.loadtxt(rec / "imu.csv", delimiter=",", skiprows=1)
    ti, w, at = (a[:, 0] - t[0]) / 1000, np.radians(a[:, 4:7]), (t - t[0]) / 1000
    vis = R.from_matrix(T[:, :3, :3])
    g, p = G.calibrate(ti, w, at, vis)
    return np.degrees(((vis[:-1].inv() * vis[1:]).inv() * (g[:-1].inv() * g[1:])).magnitude()), float(p[12])


def check(run, rec):
    t, ts = C.load_timestamps(rec / "timestamps.csv")
    final = run / "b3" / "trajectory_interpolated.txt"
    _, B, _ = C.load_trajectory(final)
    _, C0, _ = C.load_trajectory(run / "C0.txt")
    rep = json.loads((run / "b3" / "report.json").read_text())
    last = rep["stages"][-1]
    assert last["stage"] == "final BA 2" and len(B) == len(C0) == len(t), (last["stage"], len(B), len(C0), len(t))
    _, Q, s = E.umeyama(C0[:, :3, 3], B[:, :3, 3], False)
    d = 1000 * np.linalg.norm(C0[:, :3, 3] @ Q.T + s - B[:, :3, 3], axis=1)
    step, off = gyro_steps(rec, t, B)
    v = 30 * np.linalg.norm(np.diff(B[:, :3, 3], axis=0), axis=1)
    r = dict(recording=run.name, frames=len(t), missing_frames=len(t) - rep["registered"], b3_c0_mm=float(np.sqrt((d ** 2).mean())), weakest_frame=last["min_observations_in_a_frame"],
             gyro_step_deg=float(step.max()), gyro_step_at=int(step.argmax()) + 1, gyro_step_median_deg=float(np.median(step)), gyro_steps_above_limit=[int(k) + 1 for k in np.flatnonzero(step > LIMIT["gyro_step_deg"])],
             gyro_offset_ms=1000 * off, b3_c0_max_mm=float(d.max()), b3_c0_max_at=int(d.argmax()), path_m=float(v.sum() / 30), speed_median_m_s=float(np.median(v)), speed_max_m_s=float(v.max()),
             solver=[x["termination"] for x in rep["stages"] if "termination" in x], format_errors=validate(final.read_text(), ts))
    r["flags"] = [k for k in ("missing_frames", "b3_c0_mm", "gyro_step_deg") if r[k] > LIMIT[k]] + ["weakest_frame"] * (r["weakest_frame"] < LIMIT["weakest_frame"])
    return r


def main():
    ap = argparse.ArgumentParser()
    for k in ("runs", "data", "out"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    ap.add_argument("--seqs", nargs="+", required=True)
    a = ap.parse_args()
    out = []
    for s in a.seqs:
        r = check(a.runs / s, a.data / s)
        out.append(r)
        print(f"{s} missing {r['missing_frames']} | B3-C0 {r['b3_c0_mm']:.2f} mm (max {r['b3_c0_max_mm']:.1f} at {r['b3_c0_max_at']}) | weakest {r['weakest_frame']} | gyro step max {r['gyro_step_deg']:.2f} at {r['gyro_step_at']}, median {r['gyro_step_median_deg']:.3f}, {len(r['gyro_steps_above_limit'])} above, offset {r['gyro_offset_ms']:.0f} ms | speed {r['speed_median_m_s']:.2f}/{r['speed_max_m_s']:.2f} | {set(r['solver'])} {r['format_errors']} | FLAGS {r['flags']}", flush=True)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.with_suffix(".json").write_text(json.dumps(dict(limits=LIMIT, recordings=out), indent=1) + "\n")
    with open(a.out.with_suffix(".csv"), "w", newline="") as f:
        w = csv.DictWriter(f, [k for k in out[0] if k not in ("solver", "format_errors", "gyro_steps_above_limit")], extrasaction="ignore")
        w.writeheader()
        w.writerows([{k: (round(v, 4) if isinstance(v, float) else " ".join(v) if isinstance(v, list) else v) for k, v in r.items()} for r in out])


if __name__ == "__main__":
    main()
