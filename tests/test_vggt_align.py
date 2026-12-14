#!/usr/bin/env python3
"""Checks vggt_align.py on synthetic windows with known truth.   python tests/test_vggt_align.py"""
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vggt_bench"))
from vggt_align import align_all, umeyama  # noqa: E402

B, N, W = 0.049958, 601, 128


def truth():
    t = np.linspace(0, 20, N)
    pos = np.column_stack([0.15 * np.sin(0.7 * t), 0.08 * np.sin(1.1 * t + 1), 0.05 * np.cos(0.5 * t)])
    rot = R.from_euler("xyz", np.column_stack([8 * np.sin(0.6 * t), 10 * np.sin(0.4 * t), 5 * np.cos(0.8 * t)]), degrees=True)
    return pos, rot


def windows(pos, rot, rng, noise_mm=0.0, noise_deg=0.0):
    """Each window gets its own random frame and scale, plus a smooth bend and noise, like a feed-forward model."""
    starts = list(range(0, N - W + 1, W // 2))
    if starts[-1] + W < N:
        starts.append(N - W)
    out = []
    for s in starts:
        g_rot, g_t, g_s = R.random(random_state=rng), rng.normal(0, 1, 3), np.exp(rng.normal(0, 0.3))
        u = np.linspace(-1, 1, W)[:, None]
        e = []
        bend, twist = rng.normal(0, noise_mm / 1000, 3) * u ** 2, rng.normal(0, noise_deg, 3) * u
        for offset in (0.0, B):
            r = rot[s:s + W] * R.from_euler("xyz", twist + rng.normal(0, 0.1 * noise_deg + 1e-12, (W, 3)), degrees=True)
            c = pos[s:s + W] + rot[s:s + W].apply([offset, 0, 0]) + bend + rng.normal(0, 0.1 * noise_mm / 1000 + 1e-15, (W, 3))
            r, c = g_rot * r, g_s * g_rot.apply(c) + g_t
            m = np.transpose(r.as_matrix(), (0, 2, 1))
            e.append(np.concatenate([m, -np.einsum("nij,nj->ni", m, c)[..., None]], axis=2))
        out.append(np.stack(e, axis=1).reshape(2 * W, 3, 4))
    return starts, np.array(out)


def errors(result, pos, rot):
    out = {}
    for k, (p, r) in result.items():
        g, t, _ = umeyama(p, pos, False)
        out[k] = (1000 * np.sqrt(((g.apply(p) + t - pos) ** 2).sum(1).mean()),
                  np.degrees(np.sqrt((((g * r).inv() * rot).magnitude() ** 2).mean())))
    return out


def main():
    pos, rot = truth()
    ok = True

    starts, e = windows(pos, rot, np.random.default_rng(0))
    res, rep = align_all(starts, e, B)
    for k, (mm, deg) in errors(res, pos, rot).items():
        good = mm < 1e-3 and deg < 1e-3
        ok &= good
        print(f"perfect windows   {k}: {mm:.2e} mm, {deg:.2e} deg  {'ok' if good else 'FAIL'}")
    good = starts[-1] == 473 and len(starts) == 9 and all(len(p) == N for p, _ in res.values())
    ok &= good
    print(f"601 frames -> 9 windows, the last from 473, every frame has a pose  {'ok' if good else 'FAIL'}")
    good = all(w["baseline_direction_error_deg"] < 1e-2 and w["left_right_rotation_deg"] < 1e-2 for w in rep["windows"])
    ok &= good
    print(f"baseline direction and left-right rotation are zero for perfect input  {'ok' if good else 'FAIL'}")

    runs = []
    for seed in range(20):
        starts, e = windows(pos, rot, np.random.default_rng(100 + seed), noise_mm=3.0, noise_deg=0.3)
        res, rep = align_all(starts, e, B)
        runs.append([errors(res, pos, rot)[k][0] for k in ("A0", "A1", "A2")])
        ok &= rep["A2"]["converged"]
    m = np.mean(runs, axis=0)
    print(f"bent, noisy windows, mean of 20: A0 {m[0]:.2f} mm, A1 {m[1]:.2f} mm, A2 {m[2]:.2f} mm (information only)")
    print("ALL PASS" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
