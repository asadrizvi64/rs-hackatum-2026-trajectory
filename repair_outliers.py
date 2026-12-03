#!/usr/bin/env python3
"""Repair isolated single-frame registration outliers (smoothness prior applied robustly).

    python repair_outliers.py in_traj.txt out_traj.txt [--thresh-mm 1.5 --k 6] [--scale 0.99329]

A hand-held camera cannot jump several mm for one frame and come back. For every frame we
measure how far it sits from the cubic prediction of its neighbours (k-2, k-1, k+1, k+2).
Frames above max(thresh_mm, k x median deviation) are replaced by that prediction
(position) and by SLERP between neighbours (rotation, if its rotation also deviates).
Only flagged frames change - unlike global smoothing, which blurs real motion.

--scale multiplies all positions afterwards (v3 used 0.99329, the mean Sim3 scale of the
development recordings). Under a rigid alignment, scaling about the origin or the centroid
gives the same score.
"""
import argparse
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R, Slerp

import common as C


def cubic_pred(P, k):
    # Lagrange cubic through x=-2,-1,1,2 evaluated at 0: (-1,4,4,-1)/6
    return (-P[k - 2] + 4 * P[k - 1] + 4 * P[k + 1] - P[k + 2]) / 6.0


def repair(T, thresh_mm=1.5, kmed=6.0, rot_thresh_deg=0.3, iters=3):
    T = T.copy()
    n = len(T)
    fixed = set()
    for _ in range(iters):
        P = T[:, :3, 3]
        dev = np.full(n, 0.0)
        for k in range(2, n - 2):
            dev[k] = np.linalg.norm(P[k] - cubic_pred(P, k)) * 1000
        med = np.median(dev[2:n - 2])
        thr = max(thresh_mm, kmed * med)
        bad = [k for k in range(2, n - 2) if dev[k] > thr and dev[k] >= dev[k - 1] and dev[k] >= dev[k + 1]]
        if not bad:
            break
        for k in bad:
            T[k, :3, 3] = cubic_pred(T[:, :3, 3], k)
            rots = R.from_matrix(T[[k - 1, k + 1], :3, :3])
            mid = Slerp([0, 1], rots)([0.5])[0]
            if np.degrees((mid.inv() * R.from_matrix(T[k, :3, :3])).magnitude()) > rot_thresh_deg:
                T[k, :3, :3] = mid.as_matrix()
            fixed.add(k)
    return T, sorted(fixed)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inp", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--thresh-mm", type=float, default=1.5)
    ap.add_argument("--k", type=float, default=6.0)
    ap.add_argument("--scale", type=float, default=1.0, help="multiply positions after repair")
    a = ap.parse_args()
    _, T, ts = C.load_trajectory(a.inp)
    T2, fixed = repair(T, a.thresh_mm, a.k)
    T2[:, :3, 3] *= a.scale
    a.out.parent.mkdir(parents=True, exist_ok=True)
    C.write_trajectory(a.out, ts, T2)
    print(f"repaired {len(fixed)} frames: {fixed[:30]}")


if __name__ == "__main__":
    main()
