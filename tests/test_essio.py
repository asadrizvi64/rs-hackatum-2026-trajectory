#!/usr/bin/env python3
"""Checks for E1 that need neither the dataset nor a GPU:  python tests/test_essio.py"""
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation as R

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "vggt_bench")]
import common as C  # noqa: E402
import droid_stereo as DS  # noqa: E402
import essio_prepare as P  # noqa: E402
import evaluate as E  # noqa: E402
from ref_scorer import score as ref_score  # noqa: E402

rng = np.random.default_rng(0)
K = [np.array([[570.6, 0, 631.3], [0, 568.7, 384.5], [0, 0, 1]]), np.array([[569.7, 0, 632.2], [0, 567.6, 371.2], [0, 0, 1]])]
D = [np.array([1.589, -0.378, 6.4e-4, 6.5e-5, -0.064, 1.939, 0.011, -0.217]), np.array([1.448, -0.523, 8.4e-4, 4.6e-4, -0.078, 1.800, -0.181, -0.266])]
T_lr = np.eye(4)
T_lr[:3, :3], T_lr[:3, 3] = R.from_rotvec([0.0111, 0.01, -0.0001]).as_matrix(), [0.0749, -0.001, -0.0017]


def path(n=120):
    """A smooth hand-held path: world_from_camera, metres."""
    s = np.linspace(0, 1, n)[:, None]
    f, ph = rng.uniform(0.5, 2, (1, 6)), rng.uniform(0, 6, (1, 6))
    w = np.sin(2 * np.pi * f * s + ph)
    T = np.tile(np.eye(4), (n, 1, 1))
    T[:, :3, 3], T[:, :3, :3] = 0.1 * w[:, :3], R.from_rotvec(0.3 * w[:, 3:]).as_matrix()
    return T


def test_rectified_points_share_a_row_and_give_the_right_depth():
    rot, M, b = P.rectify(K, D, T_lr)
    X = np.c_[rng.uniform(-1, 1, 500), rng.uniform(-0.6, 0.6, 500), rng.uniform(1.2, 4, 500)]  # left camera frame
    Xr = (np.linalg.inv(T_lr) @ np.c_[X, np.ones(500)].T).T[:, :3]
    uv = [cv2.projectPoints(Y, np.zeros(3), np.zeros(3), K[i], D[i])[0][:, 0] for i, Y in enumerate((X, Xr))]
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 200, 1e-12)
    l, r = (cv2.undistortPoints(uv[i][:, None], K[i], D[i], R=rot[i], P=M, criteria=crit)[:, 0] for i in (0, 1))
    depth = (X @ rot[0].T)[:, 2]
    assert np.abs(l[:, 1] - r[:, 1]).max() < 1e-3, np.abs(l[:, 1] - r[:, 1]).max()
    assert np.abs((l[:, 0] - r[:, 0]) - M[0, 0] * b / depth).max() < 1e-3
    assert abs(b - np.linalg.norm(T_lr[:3, 3])) < 1e-9


def test_reference_is_moved_into_the_rectified_camera():
    """A fixed world point must project to the same place through the raw pose and through the rectified pose."""
    rot, M, _ = P.rectify(K, D, T_lr)
    T, X = path(1)[0], np.array([0.2, -0.1, 2.5])
    raw = T[:3, :3].T @ (X - T[:3, 3])
    rect = P.to_rectified(R.from_matrix(T[:3, :3]), rot[0]).as_matrix().T @ (X - T[:3, 3])
    assert np.allclose(rot[0] @ raw, rect)


def test_reference_interpolation_rejects_extrapolation_and_gaps():
    t = np.array([0, 3, 6, 9, 30, 33], np.int64) * 1_000_000 + 1_759_737_428_391_772_928
    p, q = np.c_[np.arange(6.0), np.zeros((6, 2))], R.from_rotvec(np.c_[np.zeros((6, 2)), 0.1 * np.arange(6)])
    at = t[0] + np.array([-1, 0, 1_500_000, 12_000_000, 31_500_000, 33_000_000, 33_000_001], np.int64)
    pos, rot, ok = P.reference_at(t, p, q, at)
    assert ok.tolist() == [False, True, True, False, True, True, False]
    assert np.allclose(pos[ok][:, 0], [0, 0.5, 4.5, 5]) and np.allclose(rot[ok].as_rotvec()[:, 2], [0, 0.05, 0.45, 0.5])


def test_droid_export():
    """Poses in DROID units go out metric, with the rotation order x y z w kept."""
    T, b = path(), 0.0748948
    p, q = C.tq_from_poses(T)
    raw = np.c_[p * DS.DROID_BASELINE_M / b, q]
    assert np.allclose(DS.to_poses(raw, b), T, atol=1e-9)
    k = DS.scaled_intrinsics(dict(fx=500.0, fy=500.0, cx=640.0, cy=400.0, width=1280, height=800))
    assert np.allclose(k, [200, 200, 256, 160])


def test_scores_of_known_paths():
    """A rigid change of world axes scores zero. A wrong scale stays in the rigid score and goes away with a fitted scale."""
    T, times = path(), [f"{50.000018 * k:.6f}" for k in range(120)]
    G = np.eye(4)
    G[:3, :3], G[:3, 3] = R.from_rotvec([0.4, -1.1, 2.0]).as_matrix(), [3.0, -2.0, 1.0]
    S = G @ T
    S[:, :3, 3] *= 1.02
    with tempfile.TemporaryDirectory() as td:
        f = {k: Path(td) / f"{k}.txt" for k in ("ref", "rigid", "scaled", "part")}
        for k, (tt, X) in dict(ref=(times[4:-3], T[4:-3]), rigid=(times, G @ T), scaled=(times, S), part=(times[:60] + times[80:], np.r_[T[:60], T[80:]])).items():
            C.write_trajectory(f[k], tt, X)
        rigid, scaled, part = (E.score(f["ref"], f[k]) for k in ("rigid", "scaled", "part"))
        assert rigid["ate_se3"]["rmse_m"] < 2e-6 and rigid["ate_se3"]["rot_rmse_deg"] < 1e-3 and rigid["carried_forward"] == 0
        q = T[4:-3, :3, 3]
        want = 0.02 * np.sqrt(((q - q.mean(0)) ** 2).sum(1).mean())
        assert abs(scaled["ate_se3"]["rmse_m"] - want) < 2e-6 and scaled["ate_sim3"]["rmse_m"] < 2e-6 and abs(scaled["sim3_scale"] - 1 / 1.02) < 1e-5
        assert part["carried_forward"] == 20 and abs(1000 * part["ate_se3"]["rmse_m"] - ref_score(f["ref"], f["part"])["pos_rmse_mm"]) < 1e-6


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok ", name)
