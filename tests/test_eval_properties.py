#!/usr/bin/env python3
"""Property tests for the scorer, checked against an independent implementation.

    python tests/test_eval_properties.py                      # synthetic handheld trajectory
    python tests/test_eval_properties.py data/seq03/trajectory.txt   # a real GT file

Every case is scored twice: by evaluate.py (SVD/Umeyama, scipy rotations) and by
tests/ref_scorer.py (Horn's quaternion method, no shared code). The two must agree to
1e-6 mm / 1e-6 deg, and each result must match what the perturbation should produce.
If evo is installed (pip install evo), it is used as a third opinion on one noisy case.
"""
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE))
import evaluate as EV  # noqa: E402
import ref_scorer as RS  # noqa: E402

TMP = Path(tempfile.mkdtemp())


def synthetic(n=601, seed=0):
    """Smooth ~0.3 m handheld sweep at 30 Hz, timestamps in ms."""
    rng = np.random.default_rng(seed)
    t = 1000.0 * np.arange(n) / 30.0 + 749481.121
    s = np.linspace(0, 1, n)[:, None]
    f = rng.uniform(0.5, 2.5, (3, 3)); ph = rng.uniform(0, 2 * np.pi, (3, 3))
    p = sum(0.05 * np.sin(2 * np.pi * f[k] * s * 3 + ph[k]) for k in range(3))
    rv = sum(0.15 * np.sin(2 * np.pi * f[k][::-1] * s * 2 + ph[k][::-1]) for k in range(3))
    return t, p, R.from_rotvec(rv).as_quat()


def write(path, t, p, q, order="xyzw"):
    with open(path, "w") as fh:
        for i in range(len(t)):
            qq = q[i] if order == "xyzw" else q[i][[3, 0, 1, 2]]
            fh.write(f"{t[i]:.3f} {p[i,0]:.9f} {p[i,1]:.9f} {p[i,2]:.9f} "
                     f"{qq[0]:.12f} {qq[1]:.12f} {qq[2]:.12f} {qq[3]:.12f}\n")


def main():
    if len(sys.argv) > 1:
        gt = Path(sys.argv[1]); t, p, q = RS.read_traj(gt)
    else:
        t, p, q = synthetic(); gt = TMP / "gt.txt"; write(gt, t, p, q)
    rng = np.random.default_rng(1)
    Rq = R.from_quat(q)
    c = p.mean(0); rms = np.sqrt(np.mean(np.sum((p - c) ** 2, 1)))
    results = []

    def case(name, t2, p2, q2, expect, order="xyzw"):
        est = TMP / "est.txt"; write(est, t2, p2, q2, order)
        a = EV.score(gt, est); b = RS.score(gt, est)
        pa, ra = a["score_m"] * 1e3, a["score_rot_deg"]
        pb, rb = b["pos_rmse_mm"], b["rot_rmse_deg"]
        agree = abs(pa - pb) < 1e-6 and abs(ra - rb) < 1e-6
        ok = agree and expect(pa, ra)
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name:<42} evaluate.py {pa:8.4f} mm {ra:8.4f} deg | "
              f"ref {pb:8.4f} mm {rb:8.4f} deg{'' if agree else '  <-- scorers disagree'}")

    A = R.random(random_state=7); tA = np.array([3.0, -2.0, 7.0])
    keep = np.sort(rng.choice(len(t), int(0.9 * len(t)), replace=False)); keep[0] = 0
    flip = np.where(rng.random(len(q)) < 0.5, -1, 1)[:, None]
    Ti = Rq.inv()

    case("1 GT vs itself", t, p, q, lambda a, r: a < 1e-5 and r < 1e-5)
    case("2 random rigid world change", t, A.apply(p) + tA, (A * Rq).as_quat(), lambda a, r: a < 1e-5 and r < 1e-5)
    case(f"3 +1% scale (expect {10 * rms:.3f} mm)", t, c + 1.01 * (p - c), q,
         lambda a, r: abs(a - 10 * rms) < 0.05 * 10 * rms and r < 1e-5)
    # Position noise also tilts the position-fitted alignment, so a small rotation error is expected.
    case("4 1 mm/axis noise (expect ~1.73 mm)", t, p + rng.normal(0, 1e-3, p.shape), q,
         lambda a, r: 1.6 < a < 1.86 and r < 0.15)
    case("5 1 deg camera-frame rotation offset", t, p, (Rq * R.from_euler("x", 1, degrees=True)).as_quat(),
         lambda a, r: a < 1e-5 and abs(r - 1) < 1e-3)
    case("6 random quaternion sign flips", t, p, q * flip, lambda a, r: a < 1e-5 and r < 1e-5)
    case("7 drop 10% of frames (carry forward)", t[keep], p[keep], q[keep], lambda a, r: a > 0.01)
    case("8 quaternions written wxyz (bug)", t, p, q, lambda a, r: a < 1e-5 and r > 5, order="wxyz")
    case("9 poses shifted by one frame", t, np.roll(p, 1, 0), np.roll(q, 1, 0), lambda a, r: a > 0.1)
    case("10 inverted poses (cam_from_world)", t, -Ti.apply(p), Ti.as_quat(), lambda a, r: a > 5 and r > 5)

    try:
        from evo.core import metrics, sync
        from evo.core.trajectory import PoseTrajectory3D
        pn = p + rng.normal(0, 1e-3, p.shape)
        est = TMP / "est.txt"; write(est, t, pn, q)
        ref, e = sync.associate_trajectories(PoseTrajectory3D(p, q[:, [3, 0, 1, 2]], t),
                                             PoseTrajectory3D(pn, q[:, [3, 0, 1, 2]], t), max_diff=0.5)
        e.align(ref, correct_scale=False)
        m = metrics.APE(metrics.PoseRelation.translation_part); m.process_data((ref, e))
        ev = m.get_statistic(metrics.StatisticsType.rmse) * 1e3
        ours = EV.score(gt, est)["score_m"] * 1e3
        ok = abs(ev - ours) < 1e-6; results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  11 evo third opinion (noisy case)            evaluate.py {ours:8.4f} mm | evo {ev:8.4f} mm")
    except ImportError:
        print("SKIP  11 evo third opinion (pip install evo to enable)")

    print("\nALL PASS" if all(results) else "\nSOME FAILED")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
