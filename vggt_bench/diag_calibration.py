#!/usr/bin/env python3
"""D-CAL, DIAGNOSTIC THAT USES THE REFERENCE TRAJECTORY. Its numbers are upper limits, never results.

Question: how much of the remaining error could any static calibration explain?
  1. Hold the camera poses fixed, at the reference or at an image-based trajectory.
  2. Fit groups of calibration values together with all 3D points (Gauss-Newton, points eliminated, Cauchy loss 1 px).
  3. Put the values fitted at the reference into a copy of the database and run the normal B backend with it.

    python vggt_bench/diag_calibration.py --db seq01.db --rec data/seq01 --tracks B2.txt --start C0.txt --out diag/seq01
"""
import argparse
import json
import shutil
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import common as C  # noqa: E402
import refine_from_poses as B  # noqa: E402

# mounting (rotation, m), delay (s), right camera (rotation, m), then per camera: focal length, centre (px), k1 k2 p1 p2
GROUPS = {"mount": range(0, 6), "delay": range(6, 7), "right": range(7, 13), "pinhole": [13, 14, 15, 20, 21, 22], "distortion": [16, 17, 18, 19, 23, 24, 25, 26]}
UNIT = np.array([1e-3] * 3 + [1e-3] * 3 + [1e-3] + [1e-4] * 3 + [1e-4] * 3 + ([1.0] * 3 + [1e-3] * 4) * 2)  # rough size of one sensible step
N = len(UNIT)


def gather(db, T, every):
    """Observations of the tracks triangulated with an image-based trajectory."""
    rec = B.load_empty(db)
    B.set_poses(rec, T)
    rec = B.retriangulate(rec, db)
    rig = next(iter(rec.rigs.values()))
    right = np.asarray(next(iter(rig.non_ref_sensors.values())).matrix())
    K = np.array(next(iter(rec.cameras.values())).params)[:4]
    info = {i: (B.frame_index(im.name), im.name.startswith("right/"), np.array([p.xy for p in im.points2D]).reshape(-1, 2)) for i, im in rec.images.items()}
    f, r, j, uv, X = [], [], [], [], []
    for n, p in enumerate(list(rec.points3D.values())[::every]):
        X.append(p.xyz)
        for e in p.track.elements:
            a, b, xy = info[e.image_id]
            f.append(a), r.append(b), j.append(n), uv.append(xy[e.point2D_idx])
    return np.array(f), np.array(r), np.array(j), np.array(uv), np.array(X), K, right


class Problem:
    def __init__(self, data, times, T):
        self.f, self.r, self.j, self.uv, self.X0, self.K, self.right = data
        self.T, self.t = T, (times - times[0]) / 1000
        self.cut = np.flatnonzero(np.r_[True, np.diff(self.j) > 0])

    def poses(self, delay):
        if delay == 0:
            return self.T
        at = np.clip(self.t + delay, self.t[0], self.t[-1])
        return C.interp_poses(self.t, self.T, at)

    def project(self, p, X):
        T = self.poses(p[6])[self.f]
        x = np.einsum("nji,nj->ni", T[:, :3, :3], X[self.j] - T[:, :3, 3])
        x = (x - p[3:6]) @ R.from_rotvec(p[:3]).as_matrix()  # left camera
        Rc = R.from_rotvec(p[7:10]).as_matrix() @ self.right[:, :3]
        x = np.where(self.r[:, None], x @ Rc.T + self.right[:, 3] + p[10:13], x)
        u, v = x[:, 0] / x[:, 2], x[:, 1] / x[:, 2]
        q = np.where(self.r[:, None], p[20:27], p[13:20])
        s = u * u + v * v
        d = 1 + q[:, 3] * s + q[:, 4] * s * s
        ud = u * d + 2 * q[:, 5] * u * v + q[:, 6] * (s + 2 * u * u)
        vd = v * d + q[:, 5] * (s + 2 * v * v) + 2 * q[:, 6] * u * v
        return np.stack([(self.K[0] + q[:, 0]) * ud + self.K[2] + q[:, 1], (self.K[1] + q[:, 0]) * vd + self.K[3] + q[:, 2]], 1)

    def fit(self, free, p, X, iterations=15):
        free = np.array(sorted(free), int)
        lam, res = 1e-4, self.project(p, X) - self.uv
        cost = lambda e: float(np.log1p((e ** 2).sum(1)).sum())
        now = cost(res)
        for _ in range(iterations):
            w = 1 / (1 + (res ** 2).sum(1))
            Jx = np.stack([(self.project(p, X + h) - self.uv - res) / 1e-5 for h in 1e-5 * np.eye(3)], 2)
            V = np.add.reduceat(w[:, None, None] * np.einsum("nik,nil->nkl", Jx, Jx), self.cut)
            gx = np.add.reduceat(w[:, None] * np.einsum("nik,ni->nk", Jx, res), self.cut)
            S, g = np.zeros((len(free), len(free))), np.zeros(len(free))
            if len(free):
                Jp = np.stack([(self.project(p + 0.01 * UNIT[k] * np.eye(N)[k], X) - self.uv - res) / 0.01 for k in free], 2)  # per unit step
                S = np.einsum("n,nik,nil->kl", w, Jp, Jp, optimize=True)
                g = np.einsum("n,nik,ni->k", w, Jp, res, optimize=True)
                W = np.add.reduceat(w[:, None, None] * np.einsum("nik,nil->nkl", Jp, Jx), self.cut)
            for _ in range(6):
                Vi = np.linalg.inv(V + lam * np.einsum("nkk->n", V)[:, None, None] * np.eye(3) + 1e-9 * np.eye(3))
                dp = np.zeros(N)
                y = np.zeros(0)
                if len(free):
                    WV = np.einsum("nkl,nlm->nkm", W, Vi)
                    A = S - np.einsum("nkl,nml->km", WV, W)
                    y = np.linalg.solve(A + lam * np.diag(np.diag(S)), -(g - np.einsum("nkl,nl->k", WV, gx)))
                    dp[free] = y * UNIT[free]
                dX = -np.einsum("nkl,nl->nk", Vi, gx + (np.einsum("nkl,k->nl", W, y) if len(free) else 0))
                r2 = self.project(p + dp, X + dX) - self.uv
                new = cost(r2)
                if new < now:
                    break
                lam *= 10
            else:
                break
            done = now - new < 1e-6 * now
            p, X, res, now, lam = p + dp, X + dX, r2, new, max(lam / 10, 1e-8)
            if done:
                break
        return p, X, res, now


def describe(p):
    out = {"mount_deg": np.degrees(p[:3]), "mount_mm": 1000 * p[3:6], "delay_ms": 1000 * p[6:7], "right_deg": np.degrees(p[7:10]), "right_mm": 1000 * p[10:13]}
    for n, k in (("left", 13), ("right", 20)):
        out[f"{n}_f_cx_cy_px"], out[f"{n}_k1_k2_p1_p2"] = p[k:k + 3], p[k + 3:k + 7]
    return {k: np.round(v, 4).tolist() for k, v in out.items()}


def corrected_database(src, dst, p, K, right):
    """Keypoints moved to where an ideal pinhole camera with the original intrinsics would see them; new right pose."""
    shutil.copy(src, dst)
    c = sqlite3.connect(dst)
    for i, name in c.execute("select image_id, name from images").fetchall():
        rows, cols, b = c.execute("select rows, cols, data from keypoints where image_id = ?", (i,)).fetchone()
        k = np.frombuffer(b, np.float32).reshape(rows, cols).copy()
        q = p[20:27] if name.startswith("right/") else p[13:20]
        ud, vd = (k[:, 0] - K[2] - q[1]) / (K[0] + q[0]), (k[:, 1] - K[3] - q[2]) / (K[1] + q[0])
        u, v = ud.copy(), vd.copy()
        for _ in range(20):
            s = u * u + v * v
            d = 1 + q[3] * s + q[4] * s * s
            u, v = (ud - 2 * q[5] * u * v - q[6] * (s + 2 * u * u)) / d, (vd - q[5] * (s + 2 * v * v) - 2 * q[6] * u * v) / d
        k[:, 0], k[:, 1] = u * K[0] + K[2], v * K[1] + K[3]
        c.execute("update keypoints set data = ? where image_id = ?", (k.tobytes(), i))
    x = (R.from_rotvec(p[7:10]) * R.from_matrix(right[:, :3])).as_quat()
    c.execute("update rig_sensors set sensor_from_rig = ?", (np.r_[x[3], x[:3], right[:, 3] + p[10:13]].astype(np.float64).tobytes(),))
    c.commit()
    c.close()


def main():
    ap = argparse.ArgumentParser()
    for k in ("db", "rec", "tracks", "start", "out"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    ap.add_argument("--first-frame", type=int, default=45, help="earlier frames are not used in the fit: the reference is faulty there")
    ap.add_argument("--every", type=int, default=2, help="use every n-th point in the fit")
    ap.add_argument("--no-backend", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    raw, times = C.load_timestamps(a.rec / "timestamps.csv")
    raw = np.asarray(raw, float)
    V, G = C.load_trajectory(a.tracks)[1], C.load_trajectory(a.rec / "trajectory.txt")[1]
    f, r, j, uv, X, K, right = gather(a.db, V, a.every)
    keep = f >= a.first_frame
    size = np.bincount(j[keep], minlength=len(X))
    keep &= size[j] >= 4
    _, j = np.unique(j[keep], return_inverse=True)
    data = (f[keep], r[keep], j, uv[keep], X[np.unique(np.flatnonzero((size >= 4)))], K, right)
    print(f"{len(j)} observations of {j.max() + 1} points, {time.time() - t0:.0f} s", flush=True)
    a.out.mkdir(parents=True, exist_ok=True)
    report, fitted = {"observations": len(j)}, None
    steps = (("as calibrated", []), ("+ mounting and delay", ["mount", "delay"]), ("+ right camera", ["mount", "delay", "right"]), ("+ focal length, centre", ["mount", "delay", "right", "pinhole"]), ("+ distortion", list(GROUPS)))
    for source, T in (("images", V), ("reference", G)):
        P = Problem(data, raw, T)
        p, Y = np.zeros(N), data[4]
        if source == "reference":  # same world for the start values of the points
            from vggt_align import umeyama
            g, t, _ = umeyama(V[a.first_frame:, :3, 3], G[a.first_frame:, :3, 3], False)
            Y = g.apply(Y) + t
        report[source] = []
        for name, groups in steps:
            use = [x for x in groups if source == "reference" or x not in ("mount", "delay")]
            p, Y, e, cost = P.fit([k for x in use for k in GROUPS[x]], p, Y)
            n = np.linalg.norm(e, axis=1)
            row = {"fitted": name, "cost_per_observation": round(cost / len(e), 5), "median_px": round(float(np.median(n)), 4), "p90_px": round(float(np.percentile(n, 90)), 4), **describe(p)}
            report[source].append(row)
            print(f"{source:9s} {name:26s} cost {row['cost_per_observation']:.5f}  median {row['median_px']:.4f} px  p90 {row['p90_px']:.4f}  {time.time() - t0:.0f} s", flush=True)
        print({k: v for k, v in row.items() if isinstance(v, list)}, flush=True)
        fitted = p
    (a.out / "report.json").write_text(json.dumps(report, indent=2))
    np.save(a.out / "calibration_from_reference.npy", fitted)
    if a.no_backend:
        return
    db = a.out / "database.db"
    corrected_database(a.db, db, fitted, K, right)
    E, stages = B.refine(db, C.load_trajectory(a.start)[1], "stereo_first", verbose=False)
    B.write_outputs(a.out, times, E)
    db.unlink()
    print(f"backend done, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
