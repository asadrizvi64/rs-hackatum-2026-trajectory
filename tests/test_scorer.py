#!/usr/bin/env python3
"""Prove the scorer and exporter before trusting any trajectory (review point 1).

    python tests/test_scorer.py path/to/seqXX/trajectory.txt     # use a real GT file
    python tests/test_scorer.py                                   # falls back to a synthetic GT

Checks (all must PASS):
  1. GT written through our submission writer and re-read scores exactly 0
  2. a rigid change of world frame applied to positions AND orientations scores 0
  3. a 1% translation scale error survives rigid alignment (scorer must not hide scale)
  4. a one-frame timestamp offset is detected (non-zero error)
  5. a missing span is carried forward (official rule), not interpolated, and costs error
"""
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as C  # noqa: E402
from evaluate import score  # noqa: E402


def synthetic_gt(n=600):
    t = np.arange(n) / 30.0
    p = np.stack([0.3 * np.sin(0.7 * t), 0.2 * np.sin(0.5 * t + 1), 0.1 * np.sin(0.9 * t)], 1)
    q = R.from_euler("zyx", np.stack([0.6 * np.sin(0.6 * t), 0.3 * np.sin(0.8 * t), 0.2 * np.sin(1.3 * t)], 1)).as_quat()
    T = C.poses_from_tq(p, q)
    T = C.inv(T[0]) @ T
    ts = [f"{1732712345678.0 + 1000 * x:.3f}" for x in t]
    return ts, T


def run(gt_path=None):
    tmp = Path(tempfile.mkdtemp())
    if gt_path:
        t_raw, T, ts = C.load_trajectory(Path(gt_path))
    else:
        ts, T = synthetic_gt()
    gt = tmp / "gt.txt"
    C.write_trajectory(gt, ts, T)
    results = []

    def check(name, est_T, est_ts, expect_zero, extra=None):
        p = tmp / f"{name}.txt"
        C.write_trajectory(p, est_ts, est_T)
        r = score(gt, p)
        e_mm, e_deg = r["score_m"] * 1000, r["score_rot_deg"]
        ok = (e_mm < 1e-3 and e_deg < 1e-4) if expect_zero else (e_mm > 0.05 or e_deg > 0.01)
        if extra:
            ok = ok and extra(r)
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name:<28} pos {e_mm:10.4f} mm  rot {e_deg:8.4f} deg")

    check("1 identity round-trip", T, ts, True)
    W = C.se3(R.from_euler("xyz", [17, -40, 123], degrees=True), [2.0, -5.0, 0.7])
    check("2 rigid world change", W @ T, ts, True)
    S = T.copy()
    S[:, :3, 3] *= 1.01
    extent = np.linalg.norm(T[:, :3, 3] - T[:, :3, 3].mean(0), axis=1)
    check("3 1% scale error", S, ts, False,
          lambda r: r["score_m"] > 0.3 * 0.01 * np.sqrt(np.mean(extent ** 2)))
    shifted = np.concatenate([T[:1], T[:-1]])          # pose k reported at timestamp k+1
    check("4 one-frame offset", shifted, ts, False)
    keep = np.ones(len(T), bool)
    keep[200:215] = False                               # 0.5 s missing
    check("5 missing span (carry fwd)", T[keep], [s for s, k in zip(ts, keep) if k], False,
          lambda r: r["carried_forward"] == 15)
    print("\nALL PASS" if all(results) else "\n!!! SOME CHECKS FAILED - do not trust scores yet")
    return all(results)


if __name__ == "__main__":
    sys.exit(0 if run(sys.argv[1] if len(sys.argv) > 1 else None) else 1)
