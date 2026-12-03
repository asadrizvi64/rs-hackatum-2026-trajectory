#!/usr/bin/env python3
"""Combine several postprocessed trajectories of the SAME recording into one (no runtime limit => use it).

    python ensemble.py data/seq_11 runs/seq_11_r*/trajectory.txt basalt/seq_11/trajectory.txt \
        -o submit/seq_11/trajectory.txt

1. pairwise SE3-aligned position RMSE between all runs (same rule the scorer uses)
2. medoid = run that agrees best with the others; runs far from it are rejected as failures
   (one failed run in the average would cost more than the averaging gains)
3. remaining runs are rigidly aligned to the medoid (positions AND orientations), then averaged
   per frame: mean position, chordal mean rotation
Inputs must be postprocess.py outputs (one pose per frame, identical timestamps).
"""
import argparse
from pathlib import Path

import numpy as np

import common as C
from evaluate import umeyama


def rmse_aligned(Pa, Pb):
    _, Rm, t = umeyama(Pb, Pa, False)
    return float(np.sqrt(np.mean(np.sum((Pb @ Rm.T + t - Pa) ** 2, 1))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rec", type=Path, help="recording folder (for timestamps.csv / imu.csv)")
    ap.add_argument("runs", type=Path, nargs="+")
    ap.add_argument("-o", "--out", type=Path, required=True)
    ap.add_argument("--mode", choices=["mean", "medoid"], default="mean")
    ap.add_argument("--reject-factor", type=float, default=3.0)
    ap.add_argument("--reject-min-m", type=float, default=0.05)
    ap.add_argument("--calib", type=Path)
    ap.add_argument("--gyro-unit", default="deg", choices=["deg", "rad"])
    a = ap.parse_args()

    tf, tf_raw = C.load_timestamps(a.rec / "timestamps.csv")
    Ts = []
    for r in a.runs:
        t_raw, T, _ = C.load_trajectory(r)
        if len(T) != len(tf):
            raise SystemExit(f"{r}: {len(T)} poses but {len(tf)} frames - run postprocess.py first")
        Ts.append(T)
    K = len(Ts)
    P = [T[:, :3, 3] for T in Ts]
    D = np.zeros((K, K))
    for i in range(K):
        for j in range(K):
            if i != j:
                D[i, j] = rmse_aligned(P[i], P[j])
    med = int(np.argmin([np.median(np.delete(D[i], i)) if K > 1 else 0 for i in range(K)]))
    others = np.delete(D[med], med)
    thr = max(a.reject_factor * (np.median(others) if K > 1 else 0), a.reject_min_m)
    keep = [k for k in range(K) if k == med or D[med, k] <= thr]
    for k in range(K):
        tag = "MEDOID" if k == med else ("keep" if k in keep else "REJECT")
        print(f"  {tag:<7} {D[med, k]:.4f} m from medoid  {a.runs[k]}")

    if a.mode == "medoid" or len(keep) == 1:
        out = Ts[med]
    else:
        Ps, Ms = [], []
        for k in keep:
            _, Rm, t = umeyama(P[k], P[med], False)
            Ps.append(P[k] @ Rm.T + t)
            Ms.append(np.einsum("ij,njk->nik", Rm, Ts[k][:, :3, :3]))
        Pm = np.mean(Ps, 0)
        U, _, Vt = np.linalg.svd(np.mean(Ms, 0))           # chordal L2 mean, projected back to SO(3)
        d = np.sign(np.linalg.det(U @ Vt))
        U[:, :, 2] *= d[:, None]
        out = np.tile(np.eye(4), (len(tf), 1, 1))
        out[:, :3, :3] = U @ Vt
        out[:, :3, 3] = Pm
    out = C.inv(out[0]) @ out
    a.out.parent.mkdir(parents=True, exist_ok=True)
    C.write_trajectory(a.out, tf_raw, out)
    print(f"{a.mode} of {len(keep)}/{K} runs -> {a.out}")

    if (a.rec / "imu.csv").exists():
        cal = C.parse_calibration(a.calib or a.rec / "calibration.json")
        imu = C.load_imu(a.rec / "imu.csv", gyro_unit=a.gyro_unit)
        for name, T in [("ensemble", out)] + [(f"run{k}", Ts[k]) for k in keep]:
            m = C.gyro_consistency(imu, cal.T_left_imu[:3, :3], tf, T)
            print(f"  gyro residual {m['gyro_resid_rms_dps']:6.2f} dps  {name}")


if __name__ == "__main__":
    main()
