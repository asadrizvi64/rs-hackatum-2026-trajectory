#!/usr/bin/env python3
"""All recordings show the same rigid scene. Two uses of that:

  size    (T5) size of the shared scene in each recording's own reconstruction. No reference trajectory is used.
  locate  (T4, DIAGNOSTIC THAT USES THE REFERENCE) locate one recording in a map made from another one, then ask
          whether this second opinion sides with the image trajectory or with the reference.

    python vggt_bench/scene_map.py --root D:/runs --data data --out out/scene seq01 seq03 seq06
"""
import argparse
import itertools
import json
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np
from scipy.signal import butter, filtfilt
from scipy.spatial.transform import Rotation as R

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import common as C  # noqa: E402
import refine_from_poses as B  # noqa: E402
from vggt_align import umeyama  # noqa: E402

MIN_VIEWS, MIN_ANGLE_DEG = 8, 4.0
MIN_COS, MAX_RATIO = 0.88, 0.85      # descriptor similarity, ratio of the angles to the best and second-best match
SAMPLE_LIMIT_M, LIMIT_M = 0.03, 0.012
FIRST = 45
BANDS = {"below 0.15 Hz": (None, 0.15), "0.15 to 0.5 Hz": (0.15, 0.5), "0.5 to 5 Hz": (0.5, 5.0)}


def cloud(db, T, cache):
    """Well-observed 3D points of one recording, a mean descriptor each, and all their image observations."""
    if cache.exists():
        with np.load(cache) as z:
            return {k: z[k] for k in z}
    rec = B.load_empty(db)
    B.set_poses(rec, T)
    rec = B.retriangulate(rec, db)
    c = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    des = {i: np.frombuffer(b, np.uint8).reshape(r, k) for i, r, k, b in c.execute("select image_id, rows, cols, data from descriptors")}
    c.close()
    centre = {i: np.asarray(im.cam_from_world().inverse().translation) for i, im in rec.images.items()}
    info = {i: (B.frame_index(im.name), im.name.startswith("right/"), np.array([p.xy for p in im.points2D]).reshape(-1, 2)) for i, im in rec.images.items()}
    X, F, depth, obs = [], [], [], []
    for p in rec.points3D.values():
        e = p.track.elements
        if len(e) < MIN_VIEWS:
            continue
        ray = np.array([centre[q.image_id] for q in e]) - p.xyz
        dist = np.linalg.norm(ray, axis=1)
        ray /= dist[:, None]
        if np.degrees(np.arccos(np.clip((ray @ ray[0]).min(), -1, 1))) < MIN_ANGLE_DEG:
            continue
        d = np.mean([des[e[k].image_id][e[k].point2D_idx].astype(np.float32) for k in np.linspace(0, len(e) - 1, 8).astype(int)], 0)
        obs += [(len(X), info[q.image_id][0], info[q.image_id][1], *info[q.image_id][2][q.point2D_idx]) for q in e]
        X.append(p.xyz)
        F.append(d / np.linalg.norm(d))
        depth.append(np.median(dist))
    out = dict(X=np.array(X), F=np.array(F, np.float32), depth=np.array(depth), obs=np.array(obs))
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez(cache, **out)
    return out


def match(a, b, seed=0, limit=LIMIT_M):
    """Same scene points in two clouds: descriptors, then one similarity transform. Returns index pairs, rotation, shift, scale (a to b)."""
    M = a["F"] @ b["F"].T
    j, i, n = M.argmax(1), M.argmax(0), np.arange(len(M))
    best = M[n, j].copy()
    M[n, j] = -1
    m = np.flatnonzero((i[j] == n) & (best > MIN_COS) & (np.arccos(np.clip(best, -1, 1)) < MAX_RATIO * np.arccos(np.clip(M.max(1), -1, 1))))
    x, y, rng, top = a["X"][m], b["X"][j[m]], np.random.default_rng(seed), np.zeros(len(m), bool)
    for _ in range(4000):
        k = rng.choice(len(x), 3, replace=False)
        r, t, s = umeyama(x[k], y[k], True)
        if 0.8 < s < 1.25:
            ok = np.linalg.norm(s * r.apply(x) + t - y, axis=1) < SAMPLE_LIMIT_M
            top = ok if ok.sum() > top.sum() else top
    for lim in (SAMPLE_LIMIT_M, 0.02, *[limit] * 6):
        r, t, s = umeyama(x[top], y[top], True)
        top = np.linalg.norm(s * r.apply(x) + t - y, axis=1) < lim
    return m[top], j[m[top]], r, t, s


def size_ratio(x, y):
    """Symmetric scale y/x: the noise of both clouds cancels to first order."""
    return float(np.sqrt(umeyama(x, y, True)[2] / umeyama(y, x, True)[2]))


def locate(target, world, T, K, right, limit):
    """Poses of the target's frames from its 2D observations and the OTHER recording's 3D points. T only gives the start."""
    ia, ib, r, t, s = match(target, world, limit=limit)
    new = np.full(len(target["X"]), -1)
    new[ia] = ib
    o = target["obs"][new[target["obs"][:, 0].astype(int)] >= 0]
    X, frame, is_right, uv = world["X"][new[o[:, 0].astype(int)]], o[:, 1].astype(int), o[:, 2] > 0, o[:, 3:5]
    out, used = np.full((len(T), 4, 4), np.nan), np.zeros(len(T), int)
    for k in range(len(T)):
        m = frame == k
        used[k] = m.sum()
        if used[k] < 20:
            continue
        Rw, c = (r * R.from_matrix(T[k, :3, :3])), s * r.apply(T[k, :3, 3]) + t
        P, z, side = X[m], uv[m], is_right[m]
        for it in range(25):
            x = Rw.inv().apply(P - c)
            q = x + np.where(side[:, None], right, 0)
            e = np.stack([K[0] * q[:, 0] / q[:, 2] + K[2], K[1] * q[:, 1] / q[:, 2] + K[3]], 1) - z
            scale = max(16.0 * 0.5 ** it, 1.0)
            w = 1 / (1 + (e ** 2).sum(1) / scale ** 2)
            D = np.zeros((len(q), 2, 3))
            D[:, 0, 0], D[:, 0, 2], D[:, 1, 1], D[:, 1, 2] = K[0] / q[:, 2], -K[0] * q[:, 0] / q[:, 2] ** 2, K[1] / q[:, 2], -K[1] * q[:, 1] / q[:, 2] ** 2
            S = np.zeros((len(q), 3, 3))  # x changes by x cross dr for a small rotation dr of the camera
            S[:, 0, 1], S[:, 0, 2], S[:, 1, 0], S[:, 1, 2], S[:, 2, 0], S[:, 2, 1] = -x[:, 2], x[:, 1], x[:, 2], -x[:, 0], -x[:, 1], x[:, 0]
            J = np.concatenate([np.einsum("nij,njk->nik", D, S), -D], 2)  # rotation, then shift in the camera frame
            h = np.linalg.solve(np.einsum("n,nik,nil->kl", w, J, J) + 1e-9 * np.eye(6), -np.einsum("n,nik,ni->k", w, J, e))
            c = c + Rw.apply(h[3:])
            Rw = Rw * R.from_rotvec(h[:3])
            if it > 6 and np.abs(h).max() < 1e-8:
                break
        out[k] = np.eye(4)
        out[k, :3, :3], out[k, :3, 3] = Rw.as_matrix(), c
    return out, used, len(ia)


def band(x, lo, hi, fs=30.0):
    if lo is None:
        return filtfilt(*butter(2, hi / (fs / 2)), x, axis=0)
    return filtfilt(*butter(2, [lo / (fs / 2), hi / (fs / 2)], "band"), x, axis=0)


def judge(second, image, reference):
    """Share of (image - reference) that belongs to the reference, by speed. Everything on the reference's scale, frames 45 and later."""
    ok = ~np.isnan(second[:, 0])
    ok[:FIRST] = False
    n = np.arange(len(second))
    to = lambda p: (lambda g: g[2] * g[0].apply(p) + g[1])(umeyama(p[ok], reference[ok], True))
    s = np.stack([np.interp(n, n[ok], second[ok][:, k]) for k in range(3)], 1)
    s, i, g = to(s)[FIRST:], to(image)[FIRST:], reference[FIRST:]
    rms = lambda v: round(float(1000 * np.sqrt((v ** 2).sum(1).mean())), 3)
    rows = {}
    for name, (lo, hi) in {"all": (None, 14.9), **BANDS}.items():
        d, e = band(i - g, lo, hi), band(s - g, lo, hi)
        share = lambda a: float((a * e).sum() / (d * d).sum())
        null = [share(np.roll(d, k, 0)) for k in range(60, len(d) - 60, 12)]
        rows[name] = dict(reference_share=round(share(d), 3), chance_sd=round(float(np.std(null)), 3), second_vs_image_mm=rms(e - d), second_vs_reference_mm=rms(e), image_vs_reference_mm=rms(d))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("seqs", nargs="+")
    for k in ("root", "data", "out"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    ap.add_argument("--limit", type=float, default=0.02, help="locate: largest distance (m) between matched points after registration")
    a = ap.parse_args()
    t0 = time.time()
    V = {s: C.load_trajectory(a.root / f"b/dev1_B2_{s}/trajectory_registered.txt")[1] for s in a.seqs}
    G = {s: C.load_trajectory(a.data / s / "trajectory.txt")[1] for s in a.seqs}
    cal = {s: C.parse_calibration(a.data / s / "calibration.json") for s in a.seqs}
    cl = {}
    for s in a.seqs:
        for src, T in (("image", V[s]), ("reference", G[s])):
            cl[s, src] = cloud(a.root / f"db/{s}.db", T, a.out / f"{s}_{src}.npz")
            print(f"{s}, {src} poses: {len(cl[s, src]['X'])} points, {time.time() - t0:.0f} s", flush=True)
    report = {"size": [], "locate": []}
    for s, u in itertools.combinations(a.seqs, 2):
        i, j, *_ = match(cl[s, "image"], cl[u, "image"])
        x, y = cl[s, "image"]["X"][i], cl[u, "image"]["X"][j]
        rng = np.random.default_rng(1)
        sd = np.std([size_ratio(x[k], y[k]) for k in (rng.integers(0, len(x), len(x)) for _ in range(300))])
        report["size"].append(dict(pair=[s, u], points=len(x), ratio=round(size_ratio(x, y), 5), formal_sd=round(float(sd), 5)))
        print(report["size"][-1], flush=True)
    for s in a.seqs:
        K = [cal[s].left.fx, cal[s].left.fy, cal[s].left.cx, cal[s].left.cy]
        right = np.linalg.inv(cal[s].T_left_right)[:3, 3]
        for u in a.seqs:
            if u == s:
                continue
            for src in ("image", "reference"):
                L, used, n = locate(cl[s, "image"], cl[u, src], V[s], K, right, a.limit)
                C.write_trajectory(a.out / f"{s}_in_{u}_{src}.txt", [str(k) for k in range(len(L))], np.where(np.isnan(L), V[s], L))
                r = judge(L[:, :3, 3], V[s][:, :3, 3], G[s][:, :3, 3])
                report["locate"].append(dict(recording=s, map=u, map_poses=src, matched_points=n, median_observations=int(np.median(used)), frames_without_pose=int(np.isnan(L[:, 0, 0]).sum()), bands=r))
                print(f"{s} in the map of {u} ({src} poses): {n} points, {int(np.median(used))} observations per frame, {int(np.isnan(L[:, 0, 0]).sum())} frames without pose\n   " + " | ".join(f"{k}: share {v['reference_share']:.2f} (chance {v['chance_sd']:.2f}), to image {v['second_vs_image_mm']:.2f}, to reference {v['second_vs_reference_mm']:.2f} mm" for k, v in r.items()), flush=True)
    (a.out / "report.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
