#!/usr/bin/env python3
"""C2: refine keypoints to subpixel accuracy by aligning small image patches along each track. No ground truth.

Every track gets one reference view (a left image near the middle of the track). Each other observation is aligned to the
reference patch: affine warp, brightness gain and offset, Huber weights. The start warp comes from the estimated poses and
the point's depth, the start position is always the original keypoint, never a reprojection. An observation that fails
one check keeps its original position. The result is a copy of the database with new keypoint positions.

    python vggt_bench/subpixel.py --db seq01.db --rec data/seq01 --poses B2.txt --out runs/C2/seq01.db
    python vggt_bench/subpixel.py --self-test data/seq01
"""
import argparse
import json
import shutil
import sqlite3
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from numba import njit, prange, set_num_threads

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import common as C  # noqa: E402

RADIUS, SIGMA = 7, 4.0        # 15x15 patch with Gaussian weights
MAX_FB_PX, MAX_MOVE_PX, MIN_NCC = 0.1, 1.0, 0.9
MIN_TEXTURE = 30.0            # smaller eigenvalue of the weighted structure tensor, (grey levels / px)^2
MAX_EPIPOLAR_PX = 4.0         # limit of the matcher in C0
STATES = ("refined", "reference", "border", "flat texture", "not converged", "moved too far", "low similarity", "forward-backward")


@njit(cache=True, fastmath=True)
def sample(im, x, y):
    """Cubic (Catmull-Rom) value and gradient. x, y in COLMAP pixels: the first pixel's centre is 0.5. Caller checks the border."""
    x -= 0.5
    y -= 0.5
    i, j = int(np.floor(x)), int(np.floor(y))
    a, b = x - i, y - j
    wx = (((-0.5 * a + 1.0) * a - 0.5) * a, (1.5 * a - 2.5) * a * a + 1.0, ((-1.5 * a + 2.0) * a + 0.5) * a, (0.5 * a - 0.5) * a * a)
    dx = ((-1.5 * a + 2.0) * a - 0.5, (4.5 * a - 5.0) * a, (-4.5 * a + 4.0) * a + 0.5, (1.5 * a - 1.0) * a)
    wy = (((-0.5 * b + 1.0) * b - 0.5) * b, (1.5 * b - 2.5) * b * b + 1.0, ((-1.5 * b + 2.0) * b + 0.5) * b, (0.5 * b - 0.5) * b * b)
    dy = ((-1.5 * b + 2.0) * b - 0.5, (4.5 * b - 5.0) * b, (-4.5 * b + 4.0) * b + 0.5, (1.5 * b - 1.0) * b)
    v = gx = gy = 0.0
    for r in range(4):
        s = t = 0.0
        for c in range(4):
            p = float(im[j - 1 + r, i - 1 + c])
            s += wx[c] * p
            t += dx[c] * p
        v += wy[r] * s
        gx += wy[r] * t
        gy += dy[r] * s
    return v, gx, gy


@njit(cache=True)
def inside(im, x, y, A):
    ex = (abs(A[0, 0]) + abs(A[0, 1])) * RADIUS + 3
    ey = (abs(A[1, 0]) + abs(A[1, 1])) * RADIUS + 3
    return ex < x < im.shape[1] - ex and ey < y < im.shape[0] - ey


@njit(cache=True, fastmath=True)
def patch(im, x, y, A):
    """Patch around (x, y) sampled with the warp A, and the smaller eigenvalue of its structure tensor."""
    n = 2 * RADIUS + 1
    P = np.empty((n, n))
    a = b = c = s = 0.0
    for r in range(n):
        for q in range(n):
            u, v = q - RADIUS, r - RADIUS
            val, gx, gy = sample(im, x + A[0, 0] * u + A[0, 1] * v, y + A[1, 0] * u + A[1, 1] * v)
            w = np.exp(-(u * u + v * v) / (2 * SIGMA * SIGMA))
            P[r, q] = val
            a += w * gx * gx
            b += w * gx * gy
            c += w * gy * gy
            s += w
    a, b, c = a / s, b / s, c / s
    return P, (a + c) / 2 - np.sqrt(((a - c) / 2) ** 2 + b * b)


@njit(cache=True, fastmath=True)
def align(P, im, x, y, A0, affine, iterations=25):
    """Gauss-Newton: im(pos + A u) = gain * P(u) + offset. Returns x, y, A, converged, weighted correlation."""
    n = 2 * RADIUS + 1
    A = A0.copy()
    k = 8 if affine else 4
    gain, off, scale = 1.0, 0.0, 10.0
    x0, y0, done, ncc = x, y, False, 0.0
    res = np.empty(n * n)
    J = np.zeros(8)
    for it in range(iterations):
        if abs(x - x0) > 3 or abs(y - y0) > 3 or not inside(im, x, y, A):
            return x, y, A, False, 0.0
        H, g = np.zeros((k, k)), np.zeros(k)
        sw = sp = si = spp = sii = spi = 0.0
        m = 0
        for r in range(n):
            for q in range(n):
                u, v = float(q - RADIUS), float(r - RADIUS)
                val, gx, gy = sample(im, x + A[0, 0] * u + A[0, 1] * v, y + A[1, 0] * u + A[1, 1] * v)
                w0 = np.exp(-(u * u + v * v) / (2 * SIGMA * SIGMA))
                p = P[r, q]
                sw += w0; sp += w0 * p; si += w0 * val; spp += w0 * p * p; sii += w0 * val * val; spi += w0 * p * val
                e = val - gain * p - off
                res[m] = abs(e)
                m += 1
                if it == 0:
                    continue  # the first pass only sets gain, offset and residual scale
                w = w0 * (1.0 if abs(e) <= 1.345 * scale else 1.345 * scale / abs(e))
                J[0], J[1], J[2], J[3] = gx, gy, -p, -1.0
                if affine:
                    J[4], J[5], J[6], J[7] = gx * u, gx * v, gy * u, gy * v
                for i in range(k):
                    g[i] += w * J[i] * e
                    for j in range(i + 1):
                        H[i, j] += w * J[i] * J[j]
        vp, vi, cov = spp / sw - (sp / sw) ** 2, sii / sw - (si / sw) ** 2, spi / sw - sp * si / sw / sw
        if vp <= 1e-9 or vi <= 1e-9:
            return x, y, A, False, 0.0
        ncc = cov / np.sqrt(vp * vi)
        if it == 0:
            gain = max(cov / vp, 0.1)
            off = si / sw - gain * sp / sw
            m = 0
            for r in range(n):
                for q in range(n):
                    u, v = float(q - RADIUS), float(r - RADIUS)
                    res[m] = abs(sample(im, x + A[0, 0] * u + A[0, 1] * v, y + A[1, 0] * u + A[1, 1] * v)[0] - gain * P[r, q] - off)
                    m += 1
            scale = max(1.4826 * np.median(res), 1.0)
            continue
        scale = max(1.4826 * np.median(res), 1.0)
        for i in range(k):
            for j in range(i):
                H[j, i] = H[i, j]
            H[i, i] *= 1 + 1e-6
        if abs(np.linalg.det(H)) < 1e-12:
            return x, y, A, False, ncc
        d = np.linalg.solve(H, g)
        x -= d[0]
        y -= d[1]
        gain -= d[2]
        off -= d[3]
        if affine:
            A[0, 0] -= d[4]; A[0, 1] -= d[5]; A[1, 0] -= d[6]; A[1, 1] -= d[7]
        if d[0] * d[0] + d[1] * d[1] < 0.003 ** 2 and it > 1:
            done = True
            break
    return x, y, A, done, ncc


@njit(cache=True, parallel=True)
def refine_all(images, obs_im, obs_xy, ref, warp, affine):
    """obs_*: one row per observation. ref: row of its reference. Returns new positions, state, and diagnostics."""
    n = len(obs_im)
    new, state, info = obs_xy.copy(), np.zeros(n, np.int8), np.full((n, 4), np.nan)
    eye = np.eye(2)
    for k in prange(n):
        r = ref[k]
        if r == k:
            state[k] = 1
            continue
        R, I = images[obs_im[r]], images[obs_im[k]]
        xr, yr, x, y = obs_xy[r, 0], obs_xy[r, 1], obs_xy[k, 0], obs_xy[k, 1]
        if not inside(R, xr, yr, eye) or not inside(I, x, y, warp[k]):
            state[k] = 2
            continue
        P, tex = patch(R, xr, yr, eye)
        info[k, 0] = tex
        if tex < MIN_TEXTURE:
            state[k] = 3
            continue
        nx, ny, A, ok, ncc = align(P, I, x, y, warp[k], affine)
        info[k, 1] = np.hypot(nx - x, ny - y)
        info[k, 2] = ncc
        det = A[0, 0] * A[1, 1] - A[0, 1] * A[1, 0]
        if not ok or not 0.2 < det < 5 or not inside(I, nx, ny, A):
            state[k] = 4
            continue
        if info[k, 1] > MAX_MOVE_PX:
            state[k] = 5
            continue
        if ncc < MIN_NCC:
            state[k] = 6
            continue
        Q, _ = patch(I, nx, ny, eye)
        inv = np.array([[A[1, 1], -A[0, 1]], [-A[1, 0], A[0, 0]]]) / det
        # start 0.3 px away from the known answer, so that returning is a real test
        bx, by, _, ok, _ = align(Q, R, xr + 0.3, yr - 0.3, inv, affine)
        info[k, 3] = np.hypot(bx - xr, by - yr)
        if not ok or info[k, 3] > MAX_FB_PX:
            state[k] = 7
            continue
        new[k, 0], new[k, 1] = nx, ny
    return new, state, info


def load_images(rec_dir, names):
    """Grey images exactly as colmap_pipeline.py decodes them."""
    caps = {s: cv2.VideoCapture(str(rec_dir / f"{s}.mp4")) for s in ("left", "right")}
    out = None
    rows = {n: i for i, n in enumerate(names)}
    for side, cap in caps.items():
        k = 0
        while True:
            ok, f = cap.read()
            if not ok:
                break
            i = rows.get(f"{side}/{k:06d}.png")
            if i is not None:
                g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
                if out is None:
                    out = np.zeros((len(names), *g.shape), np.uint8)
                out[i] = g
            k += 1
        cap.release()
    return out


def observations(rec):
    """One row per observation of a 3D point, its reference row, and the start warp from the poses."""
    ids = sorted(rec.images, key=lambda i: rec.images[i].name)
    row = {i: k for k, i in enumerate(ids)}
    M = np.array([np.asarray(rec.images[i].cam_from_world().matrix()) for i in ids])
    K = np.array([np.array(rec.cameras[rec.images[i].camera_id].params)[:2] for i in ids])  # fx, fy
    left = np.array([rec.images[i].name.startswith("left/") for i in ids])
    frame = np.array([int(Path(rec.images[i].name).stem) for i in ids])
    xy = {i: np.array([p.xy for p in rec.images[i].points2D]).reshape(-1, 2) for i in ids}
    im, kp, pos, ref, X = [], [], [], [], []
    n = 0
    for p in rec.points3D.values():
        e = p.track.elements
        r = np.array([row[q.image_id] for q in e])
        cand = np.flatnonzero(left[r]) if left[r].any() else np.arange(len(r))
        best = cand[np.argmin(np.abs(frame[r[cand]] - np.median(frame[r])))]
        im.append(r)
        kp.append([q.point2D_idx for q in e])
        pos.append([xy[q.image_id][q.point2D_idx] for q in e])
        ref.append(np.full(len(r), n + best))
        X.append(np.tile(p.xyz, (len(r), 1)))
        n += len(r)
    im, kp, pos, ref, X = (np.concatenate(v) for v in (im, kp, pos, ref, X))
    cam = np.einsum("nij,nj->ni", M[im][:, :, :3], X) + M[im][:, :, 3]
    zr = cam[ref][:, 2]
    # a small step on the reference patch, at the point's depth and parallel to the reference image
    step = M[im[ref]][:, :2, :3].transpose(0, 2, 1) * (zr[:, None, None] / K[im[ref]][:, None, :])
    d = np.einsum("nij,njk->nik", M[im][:, :, :3], step)
    z = cam[:, 2]
    warp = np.stack([K[im][:, :1] * (d[:, 0] - cam[:, :1] / z[:, None] * d[:, 2]) / z[:, None], K[im][:, 1:] * (d[:, 1] - cam[:, 1:2] / z[:, None] * d[:, 2]) / z[:, None]], 1)
    return ids, im.astype(np.int32), kp, pos, ref, warp


def reverify(db, new_xy, old_xy):
    """Undo both positions of a match that fitted the two-view geometry before and no longer does."""
    c = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    undone, checked, before = set(), 0, []
    for pid, r, data, cfg, F, H in c.execute("select pair_id, rows, data, config, F, H from two_view_geometries where rows > 0"):
        j = pid % 2147483647
        i = (pid - j) // 2147483647
        m = np.frombuffer(data, np.uint32).reshape(r, 2)
        G = np.frombuffer(F if cfg == 3 else H, np.float64)
        if cfg not in (3, 6) or len(G) != 9 or not np.any(G):
            continue
        G = G.reshape(3, 3)

        def error(xy):
            a, b = (np.c_[xy[q][m[:, s]], np.ones(r)] for s, q in ((0, i), (1, j)))
            p = a @ G.T
            if cfg == 3:
                q = b @ G
                return np.abs((b * p).sum(1)) / np.sqrt(p[:, 0] ** 2 + p[:, 1] ** 2 + q[:, 0] ** 2 + q[:, 1] ** 2)
            return np.linalg.norm(p[:, :2] / p[:, 2:] - b[:, :2], axis=1)

        e0, e1 = error(old_xy), error(new_xy)
        checked += r
        before.append(np.median(e0))
        for k in np.flatnonzero((e0 <= MAX_EPIPOLAR_PX) & (e1 > MAX_EPIPOLAR_PX)):
            undone |= {(i, int(m[k, 0])), (j, int(m[k, 1]))}
    c.close()
    return undone, checked, float(np.median(before))


def run(a):
    import refine_from_poses as B
    t0 = time.time()
    rec = B.load_empty(a.db)
    B.set_poses(rec, C.load_trajectory(a.poses)[1])
    rec = B.retriangulate(rec, a.db)
    names = sorted(im.name for im in rec.images.values())
    ids, im, kp, pos, ref, warp = observations(rec)
    del rec
    print(f"{len(im)} observations, {len(np.unique(ref))} tracks, {time.time() - t0:.0f} s", flush=True)
    images = load_images(a.rec, names)
    new, state, info = refine_all(images, im, pos.astype(np.float64), ref, warp, a.model == "affine")
    print(f"aligned, {time.time() - t0:.0f} s", flush=True)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(a.db, a.out)
    c = sqlite3.connect(a.out)
    blob = {i: (r, w, np.frombuffer(b, np.float32).reshape(r, w).copy()) for i, r, w, b in c.execute("select image_id, rows, cols, data from keypoints")}
    old_xy = {i: b[:, :2].astype(np.float64) for i, (_, _, b) in blob.items()}
    new_xy = {i: v.copy() for i, v in old_xy.items()}
    image_id = np.array(ids)[im]
    assert max(np.abs(old_xy[i][k] - p).max() for i, k, p in zip(image_id[::997], kp[::997], pos[::997])) < 1e-3
    for n in np.flatnonzero(state == 0):
        new_xy[image_id[n]][kp[n]] = new[n]
    undone, checked, before = reverify(a.db, new_xy, old_xy)
    for i, k in undone:
        new_xy[i][k] = old_xy[i][k]
    for i, (r, w, b) in blob.items():
        b[:, :2] = new_xy[i]
        c.execute("update keypoints set data = ? where image_id = ?", (b.astype(np.float32).tobytes(), i))
    c.commit()
    c.close()
    ok = state == 0
    d = new[ok] - pos[ok]
    right = np.array([n.startswith("right/") for n in names])[im][ok]
    q = lambda v: np.nanpercentile(v, [5, 50, 95]).round(4).tolist()
    report = {"model": a.model, "observations": len(im), "share": {s: round(float((state == k).mean()), 4) for k, s in enumerate(STATES)},
              "undone_by_two_view_geometry": len(undone), "matches_checked": checked, "median_two_view_error_before_px": round(before, 4),
              "moved_px_p5_p50_p95": q(info[ok, 1]), "mean_move_xy_left_px": d[~right].mean(0).round(4).tolist(), "mean_move_xy_right_px": d[right].mean(0).round(4).tolist(),
              "sd_move_xy_px": d.std(0).round(4).tolist(), "texture_p5_p50_p95": q(info[:, 0]), "correlation_p5_p50_p95": q(info[:, 2]), "forward_backward_p5_p50_p95": q(info[:, 3]), "runtime_s": round(time.time() - t0, 1)}
    a.out.with_suffix(".json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=1))


def self_test(rec_dir):
    """Real frame warped by known amounts: error of the recovered positions, with video-like noise."""
    g = load_images(rec_dir, ["left/000100.png"])[0]
    kps = cv2.SIFT_create(1500).detect(g)
    p = np.array([k.pt for k in kps]) + 0.5
    p = p[(p[:, 0] > 40) & (p[:, 0] < 920) & (p[:, 1] > 40) & (p[:, 1] < 560)]
    rng = np.random.default_rng(0)
    for noise in (0.0, 2.0):
        for sh in ((0, 0), (0.25, 0), (0.5, 0.5), (-0.3, 0.7)):
            for rot_deg, s in ((0, 1.0), (3, 1.04)):
                t = np.radians(rot_deg)
                A = s * np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
                c0 = np.array([480.0, 300.0])
                off = c0 + sh - A @ c0  # x' = A x + off, in COLMAP pixels
                M = np.c_[A, off + 0.5 * A.sum(1) - 0.5]
                w = cv2.warpAffine(g, M, (960, 600), flags=cv2.INTER_LANCZOS4).astype(float) * 0.95 + 4 + rng.normal(0, noise, g.shape)
                R = np.clip(np.round(g + rng.normal(0, noise, g.shape)), 0, 255).astype(np.uint8) if noise else g
                images = np.stack([R, np.clip(np.round(w), 0, 255).astype(np.uint8)])
                truth = p @ A.T + off
                n = len(p)
                start = truth + rng.normal(0, 0.25, truth.shape)
                xy = np.r_[p, start]
                im = np.r_[np.zeros(n), np.ones(n)].astype(np.int32)
                ref = np.r_[np.arange(n), np.arange(n)]
                for affine in (True, False):
                    new, state, _ = refine_all(images, im, xy, ref, np.tile(np.eye(2) if affine else A, (2 * n, 1, 1)), affine)
                    ok = state[n:] == 0
                    e = (new[n:] - truth)[ok]
                    print(f"noise {noise} shift {sh} rot {rot_deg} scale {s} {'affine' if affine else 'shift '}: accepted {ok.mean():.2f}, before {start[ok].__sub__(truth[ok]).std():.3f} px, after {e.std():.4f} px, bias {e.mean(0).round(4)}, p99 {np.percentile(np.abs(e), 99):.3f}")


def main():
    ap = argparse.ArgumentParser()
    for k in ("db", "rec", "poses", "out"):
        ap.add_argument(f"--{k}", type=Path)
    ap.add_argument("--model", choices=("affine", "shift"), default="affine")
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--self-test", type=Path)
    a = ap.parse_args()
    set_num_threads(a.threads)
    self_test(a.self_test) if a.self_test else run(a)


if __name__ == "__main__":
    main()
