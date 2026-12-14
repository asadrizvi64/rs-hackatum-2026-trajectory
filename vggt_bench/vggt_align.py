#!/usr/bin/env python3
"""A0, A1 and A2: turn cached VGGT window predictions into one metric trajectory (docs/PREREG_VGGT.md, section 4).

Uses only the predictions, the calibrated baseline and the timestamps. No ground truth.

    python vggt_bench/vggt_align.py --pred seq01_w128.npz --rec data/seq01 --out runs/vggt/seq01
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as R

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as C  # noqa: E402

HUBER_K = 1.345
ILL_CONDITIONED = 0.10  # second / first singular value of the overlap's camera centres


class Window:
    """Camera-to-world poses of one window, in the window's own frame and scale."""

    def __init__(self, start, w2c):
        rot, t = w2c[:, :3, :3], w2c[:, :3, 3]
        c2w = np.transpose(rot, (0, 2, 1))
        centre = -np.einsum("nij,nj->ni", c2w, t)
        self.start, self.n = int(start), len(w2c) // 2
        self.cl, self.cr = centre[0::2], centre[1::2]
        self.rl, self.rr = R.from_matrix(c2w[0::2]), R.from_matrix(c2w[1::2])
        self.frames = np.arange(self.start, self.start + self.n)
        self.mid = self.start + (self.n - 1) / 2

    def moved(self, rot, t, s=1.0):
        w = object.__new__(Window)
        w.__dict__.update(self.__dict__)
        w.cl, w.cr = s * rot.apply(self.cl) + t, s * rot.apply(self.cr) + t
        w.rl, w.rr = rot * self.rl, rot * self.rr
        return w

    def baselines(self):
        return np.linalg.norm(self.cr - self.cl, axis=1)


def umeyama(x, y, with_scale):
    """rot, t, s with y ~ s * rot(x) + t"""
    mx, my = x.mean(0), y.mean(0)
    a, b = x - mx, y - my
    u, d, vt = np.linalg.svd(b.T @ a)
    f = np.array([1, 1, np.sign(np.linalg.det(u @ vt))])
    m = (u * f) @ vt
    s = float((d * f).sum() / (a ** 2).sum()) if with_scale else 1.0
    return R.from_matrix(m), my - s * m @ mx, s


def shared(a, b):
    """indices of the common frames in windows a and b"""
    f = np.intersect1d(a.frames, b.frames)
    return f, f - a.start, f - b.start


def chain(windows, with_scale):
    """Each window is fitted to the previous one on the left-camera centres of the overlap."""
    out = [windows[0]]
    for w in windows[1:]:
        _, i, j = shared(out[-1], w)
        out.append(w.moved(*umeyama(w.cl[j], out[-1].cl[i], with_scale)))
    return out


def nearest(windows, n):
    """Every frame takes its pose from the window with the nearest centre (ties: the earlier window)."""
    pick = np.full(n, -1)
    for f in range(n):
        ok = [k for k, w in enumerate(windows) if w.start <= f < w.start + w.n]
        pick[f] = min(ok, key=lambda k: (abs(windows[k].mid - f), k))
    pos = np.array([windows[k].cl[f - windows[k].start] for f, k in enumerate(pick)])
    rot = R.concatenate([windows[k].rl[f - windows[k].start] for f, k in enumerate(pick)])
    base = np.array([windows[k].baselines()[f - windows[k].start] for f, k in enumerate(pick)])
    return pos, rot, pick, base


def blend(windows, n):
    """Weighted mean in overlaps; weights fall linearly to zero at the window edges."""
    pos, quat = np.zeros((n, 3)), np.zeros((n, 4))
    for f in range(n):
        ws = [w for w in windows if w.start <= f < w.start + w.n]
        wt = np.array([min(f - w.start + 1, w.start + w.n - f) for w in ws], float)
        wt /= wt.sum()
        pos[f] = sum(a * w.cl[f - w.start] for a, w in zip(wt, ws))
        quat[f] = R.concatenate([w.rl[f - w.start] for w in ws]).mean(weights=wt).as_quat()
    return pos, R.from_quat(quat)


def mad_sigma(x):
    x = np.asarray(x).ravel()
    return max(1.4826 * np.median(np.abs(x - np.median(x))), 1e-9)


def huber_cost(r, k=HUBER_K):
    a = np.abs(r)
    return 0.5 * np.where(a <= k, a ** 2, 2 * k * a - k ** 2).sum()


def overlap_residuals(windows, pairs):
    """Position (m) and rotation (rad) differences in all overlaps, left and right cameras."""
    p, q = [], []
    for a, b in pairs:
        _, i, j = shared(windows[a], windows[b])
        p += [windows[a].cl[i] - windows[b].cl[j], windows[a].cr[i] - windows[b].cr[j]]
        q += [(windows[a].rl[i].inv() * windows[b].rl[j]).as_rotvec(), (windows[a].rr[i].inv() * windows[b].rr[j]).as_rotvec()]
    return np.concatenate(p), np.concatenate(q)


def joint(windows, baseline):
    """A2: one SE(3) and one scale per window, all overlaps at once. Window 0 fixes position and rotation only."""
    n = len(windows)
    pairs = [(a, b) for a in range(n) for b in range(a + 1, n) if len(shared(windows[a], windows[b])[0]) >= 3]
    p0, q0 = overlap_residuals(windows, pairs)
    sp, sq = mad_sigma(p0), mad_sigma(q0)
    sb = mad_sigma(np.concatenate([w.baselines() for w in windows]) - baseline)
    pivot = [w.cl.mean(0) for w in windows]  # rotate and scale each window about its own middle

    def apply(x):
        log_s, rest = x[:n], x[n:].reshape(n - 1, 6)
        out = []
        for k, w in enumerate(windows):
            rot = R.from_rotvec(rest[k - 1, :3]) if k else R.identity()
            t = rest[k - 1, 3:] if k else np.zeros(3)
            s = np.exp(log_s[k])
            out.append(w.moved(rot, pivot[k] + t - s * rot.apply(pivot[k]), s))
        return out

    def residuals(x):
        ws = apply(x)
        p, q = overlap_residuals(ws, pairs)
        b = np.concatenate([w.baselines() for w in ws]) - baseline
        return np.concatenate([p.ravel() / sp, q.ravel() / sq, b / sb])

    sol = least_squares(residuals, np.zeros(n + 6 * (n - 1)), loss="huber", f_scale=HUBER_K, x_scale="jac", max_nfev=200)
    info = {"sigma_position_mm": 1000 * sp, "sigma_rotation_deg": float(np.degrees(sq)), "sigma_baseline_mm": 1000 * sb,
            "overlap_pairs": len(pairs), "converged": bool(sol.success), "evaluations": int(sol.nfev),
            # reporting only, no influence on the result
            "graph_edges": [[int(windows[i].start), int(windows[j].start)] for i, j in pairs],
            "independent_cycles": len(pairs) - n + 1,  # the overlap graph is always connected
            "huber_cost_before": float(huber_cost(residuals(np.zeros(n + 6 * (n - 1))))), "huber_cost_after": float(sol.cost),
            "rotation_change_deg": [0.0] + np.round(np.degrees(np.linalg.norm(sol.x[n:].reshape(n - 1, 6)[:, :3], axis=1)), 3).tolist(),
            "shift_mm": [0.0] + np.round(1000 * np.linalg.norm(sol.x[n:].reshape(n - 1, 6)[:, 3:], axis=1), 3).tolist(),
            "scale_change_percent": np.round(100 * (np.exp(sol.x[:n]) - 1), 3).tolist()}
    return apply(sol.x), info


def switch_report(windows, pick):
    """Pose difference between the two windows at every frame where A0/A1 change window."""
    out = []
    for f in np.flatnonzero(np.diff(pick)) + 1:
        a, b = windows[pick[f - 1]], windows[pick[f]]
        i, j = f - a.start, f - b.start
        if i < a.n and j >= 0:
            out.append({"frame": int(f), "position_mm": round(float(1000 * np.linalg.norm(a.cl[i] - b.cl[j])), 3),
                        "rotation_deg": round(float(np.degrees((a.rl[i].inv() * b.rl[j]).magnitude())), 4)})
    return out


def window_report(windows, baseline):
    out = []
    for w in windows:
        b, v = w.baselines(), w.rl.inv().apply(w.cr - w.cl)
        direction = np.degrees(np.arccos(np.clip(v[:, 0] / b, -1, 1)))  # calibrated direction is +x of the left camera
        lr = np.degrees((w.rl.inv() * w.rr).magnitude())                # calibrated rotation is the identity
        out.append({"start": w.start, "median_baseline": float(np.median(b)), "metric_scale": float(baseline / np.median(b)),
                    "baseline_mad_percent": round(float(100 * np.median(np.abs(b - np.median(b))) / np.median(b)), 3),
                    "baseline_direction_error_deg": round(float(np.median(direction)), 3),
                    "left_right_rotation_deg": round(float(np.median(lr)), 4)})
    return out


def conditioning(windows):
    out = []
    for a, b in zip(windows, windows[1:]):
        _, i, _ = shared(a, b)
        sv = np.linalg.svd(a.cl[i] - a.cl[i].mean(0), compute_uv=False) / np.sqrt(len(i))
        out.append({"start": int(b.start), "frames": int(len(i)), "spread_mm": np.round(1000 * sv, 2).tolist(),
                    "ratio": round(float(sv[1] / sv[0]), 4), "ill_conditioned": bool(sv[1] < ILL_CONDITIONED * sv[0])})
    return out


def align_all(starts, w2c, baseline):
    """w2c: [windows, 2W, 3, 4]. Returns {method: (positions, rotations)} and a report."""
    raw = [Window(s, e) for s, e in zip(starts, w2c)]
    n = raw[-1].start + raw[-1].n
    report = {"windows": window_report(raw, baseline)}

    a0 = chain(raw, with_scale=True)
    pos, rot, pick, base = nearest(a0, n)
    s = baseline / np.median(base)
    result = {"A0": (s * pos, rot)}
    a0m = [w.moved(R.identity(), np.zeros(3), s) for w in a0]
    report["A0"] = {"sequence_scale": float(s), "switches": switch_report(a0m, pick)}

    metric = [w.moved(R.identity(), np.zeros(3), baseline / np.median(w.baselines())) for w in raw]
    a1 = chain(metric, with_scale=False)
    pos, rot, pick, _ = nearest(a1, n)
    result["A1"] = (pos, rot)
    report["A1"] = {"switches": switch_report(a1, pick)}
    report["overlaps"] = conditioning(a1)

    a2, info = joint(a1, baseline)
    result["A2"] = blend(a2, n)
    report["A2"] = {**info, "switches_before_blending": switch_report(a2, pick)}
    return result, report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", type=Path, required=True)
    ap.add_argument("--rec", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    z = np.load(a.pred)
    cal = C.parse_calibration(a.rec / "calibration.json")
    baseline = float(np.linalg.norm(cal.T_left_right[:3, 3]))
    _, times = C.load_timestamps(a.rec / "timestamps.csv")
    for p in range(len(z["extrinsics_w2c"])):
        result, report = align_all(z["starts"], z["extrinsics_w2c"][p], baseline)
        for name, (pos, rot) in result.items():
            assert len(pos) == len(times), "frame count differs from timestamps.csv"
            d = a.out / f"pass{p}" / name
            d.mkdir(parents=True, exist_ok=True)
            T = np.tile(np.eye(4), (len(pos), 1, 1))
            T[:, :3, :3], T[:, :3, 3] = rot.as_matrix(), pos
            for f in ("trajectory_registered.txt", "trajectory_interpolated.txt"):  # VGGT gives every frame a pose
                C.write_trajectory(d / f, times, T)
            with (d / "registration_mask.csv").open("w", newline="") as fh:
                w = csv.writer(fh, lineterminator="\n")
                w.writerow(["timestamp_ms", "registered"])
                w.writerows([t, 1] for t in times)
        report["prediction"] = json.loads(str(z["meta"]))
        (a.out / f"pass{p}" / "report.json").write_text(json.dumps(report, indent=2))
        print(f"pass {p}: wrote A0, A1, A2 to {a.out / f'pass{p}'}")


if __name__ == "__main__":
    main()
