#!/usr/bin/env python3
"""B3 start: frame-to-frame stereo odometry from the matches that are already in the C0 database. CPU only, no ground truth.

For each frame, 3D points come from its own left-right matches. The next frame's pose follows from its matches to
these points (PnP with RANSAC). Poses are chained. There is no optimisation over several frames: B3 is only a start.

    python vggt_bench/vo_start.py --db database.db --rec data/seq01 --out runs/B3/seq01/start.txt
"""
import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as C  # noqa: E402

MAX_ROW_DIFF_PX, MIN_DISPARITY_PX = 2.0, 1.0  # as in refine_from_poses.py
RANSAC_PX = 2.0
MIN_INLIERS = 12
STEPS = (1, 2, 4)  # frame distances to try, nearest first; all are in the C0 database


def odometry(db, calib):
    f, cx, cy = calib.left.fx, calib.left.cx, calib.left.cy
    base = float(np.linalg.norm(calib.T_left_right[:3, 3]))
    K = np.array([[f, 0, cx], [0, calib.left.fy, cy], [0, 0, 1.0]])
    c = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    ident = dict(c.execute("select name, image_id from images"))
    n = sum(k.startswith("left/") for k in ident)
    left, right = ([ident.get(f"{s}/{k:06d}.png") for k in range(n)] for s in ("left", "right"))
    keys = {i: np.frombuffer(b, np.float32).reshape(r, w)[:, :2].astype(np.float64) for i, r, w, b in c.execute("select image_id, rows, cols, data from keypoints")}

    def matches(i, j):
        a, b = min(i, j), max(i, j)
        row = c.execute("select rows, data from two_view_geometries where pair_id = ?", (a * 2147483647 + b,)).fetchone()
        m = np.frombuffer(row[1], np.uint32).reshape(row[0], 2) if row and row[0] else np.zeros((0, 2), np.uint32)
        return m if i < j else m[:, ::-1]

    points = []
    for k in range(n):
        m = matches(left[k], right[k])
        l, r = keys[left[k]][m[:, 0]], keys[right[k]][m[:, 1]]
        d = l[:, 0] - r[:, 0]
        ok = (d >= MIN_DISPARITY_PX) & (np.abs(l[:, 1] - r[:, 1]) <= MAX_ROW_DIFF_PX)
        z = f * base / d[ok]
        xyz = np.full((len(keys[left[k]]), 3), np.nan)
        xyz[m[ok, 0]] = np.stack([(l[ok, 0] - cx) * z / f, (l[ok, 1] - cy) * z / f, z], 1)
        points.append(xyz)

    T, inliers, step_used = np.tile(np.eye(4), (n, 1, 1)), [], []
    cv2.setRNGSeed(0)
    for k in range(1, n):
        best = None
        for s in STEPS:
            if s > k:
                break
            m = matches(left[k - s], left[k])
            X = points[k - s][m[:, 0]]
            ok = ~np.isnan(X[:, 0])
            if ok.sum() < MIN_INLIERS:
                continue
            good, rv, tv, idx = cv2.solvePnPRansac(X[ok], keys[left[k]][m[ok, 1]], K, None, iterationsCount=300, reprojectionError=RANSAC_PX, confidence=0.999, flags=cv2.SOLVEPNP_SQPNP)
            if good and idx is not None and len(idx) >= MIN_INLIERS:
                idx = idx[:, 0]
                rv, tv = cv2.solvePnPRefineLM(X[ok][idx], keys[left[k]][m[ok, 1]][idx], K, None, rv, tv)
                best = (s, rv, tv, len(idx))
                break
        if best is None:  # keep the last pose; the backend tolerates it
            T[k] = T[k - 1]
            inliers.append(0)
            step_used.append(0)
            continue
        s, rv, tv, count = best
        M = np.eye(4)
        M[:3, :3], M[:3, 3] = cv2.Rodrigues(rv)[0], tv[:, 0]
        T[k] = T[k - s] @ np.linalg.inv(M)
        inliers.append(count)
        step_used.append(s)
    c.close()
    return T, {"frames": n, "median_inliers": float(np.median(inliers)), "min_inliers": int(min(inliers)), "frames_without_pose": int(step_used.count(0)), "frames_by_step": {str(s): step_used.count(s) for s in STEPS}}


def main():
    ap = argparse.ArgumentParser()
    for k in ("db", "rec", "out"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    a = ap.parse_args()
    t0 = time.time()
    T, info = odometry(a.db, C.parse_calibration(a.rec / "calibration.json"))
    _, times = C.load_timestamps(a.rec / "timestamps.csv")
    assert len(times) == len(T)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    C.write_trajectory(a.out, times, T)
    info["runtime_s"] = round(time.time() - t0, 1)
    a.out.with_suffix(".json").write_text(json.dumps(info, indent=2))
    print(info)


if __name__ == "__main__":
    main()
