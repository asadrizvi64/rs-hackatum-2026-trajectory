#!/usr/bin/env python3
"""C5, development: use the gyroscope for the rotations. No ground truth.

1. The gyroscope is calibrated against the visual rotations of the same recording: bias (3), a 3x3 matrix for scale,
   axis errors and mounting (9), and the time offset (1).
2. Its rotations are combined with the visual ones. Differences slower than --cutoff seconds follow the images,
   faster ones follow the gyroscope. --cutoff 0 keeps the images only, a large value uses the gyroscope only.
3. Points are triangulated again and bundle adjustment solves positions and points with these rotations held fixed.

    python vggt_bench/gyro_rotation.py --db seq01.db --rec data/seq01 --start B2.txt --cutoff 4 --out runs/C5/seq01_4s
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pycolmap
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as R

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import common as C  # noqa: E402
import refine_from_poses as B  # noqa: E402

SPANS = (5, 15, 30, 60, 120, 240)  # frames


def integrate(t, w, at):
    """Gyroscope orientation at the requested times. w: rad/s, linear between samples."""
    dt = np.diff(t)
    steps = R.from_rotvec((w[:-1] + w[1:]) / 2 * dt[:, None]).as_quat()
    q = np.empty((len(t), 4))
    q[0] = 0, 0, 0, 1
    for k, (x2, y2, z2, w2) in enumerate(steps.tolist()):  # plain numbers are fast enough here
        x1, y1, z1, w1 = q[k].tolist()
        q[k + 1] = (w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                    w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2)
    k = np.clip(np.searchsorted(t, at, side="right") - 1, 0, len(t) - 2)
    h = np.clip(at - t[k], 0, None)
    mean = w[k] + (w[k + 1] - w[k]) * (h / dt[k] / 2)[:, None]
    return R.from_quat(q[k]) * R.from_rotvec(mean * h[:, None])


def calibrate(t, w, at, vis):
    """Fit the gyroscope to the visual rotations. Returns its orientation at the frames and the parameters."""
    rel = lambda q, d: q[:-d].inv() * q[d:]
    best = None
    for off in np.arange(-0.08, 0.041, 0.02):  # start values for the time offset
        a, b = rel(vis, 5).as_rotvec(), rel(integrate(t, w, at + off), 5).as_rotvec()
        m, cost = R.align_vectors(a, b)
        if best is None or cost < best[0]:
            best = (cost, m.as_matrix(), off)

    def gyro(p):
        return integrate(t, (w - p[:3]) @ p[3:12].reshape(3, 3).T, at + p[12])

    def f(p):
        g = gyro(p)
        return np.concatenate([np.degrees((rel(vis, d).inv() * rel(g, d)).as_rotvec()).ravel() / np.sqrt(d / 15) for d in (15, 60, 240)])

    s = least_squares(f, np.r_[0, 0, 0, best[1].ravel(), best[2]], x_scale=np.r_[[.001] * 3, [.01] * 9, .002], loss="soft_l1", f_scale=0.05, max_nfev=60)
    return gyro(s.x), s.x


def fuse(gyro, vis, cutoff_frames):
    """Slow differences from the images, fast ones from the gyroscope."""
    g = (vis * gyro.inv()).mean() * gyro
    d = (vis * g.inv()).as_rotvec()  # small world-frame rotation from gyroscope to images
    if cutoff_frames <= 0:
        return vis
    slow = gaussian_filter1d(d, cutoff_frames / (2 * np.pi), axis=0, mode="nearest") if np.isfinite(cutoff_frames) else np.zeros_like(d)
    return R.from_rotvec(slow) * g


def position_bundle(rec, scale_px=1.0):
    o = pycolmap.BundleAdjustmentOptions()
    o.refine_focal_length = o.refine_principal_point = o.refine_extra_params = o.refine_sensor_from_rig = False
    o.constant_rig_from_world_rotation = True
    o.print_summary = False
    o.ceres.loss_function_type = pycolmap.LossFunctionType.CAUCHY
    o.ceres.loss_function_scale = scale_px
    o.ceres.solver_options.max_num_iterations = 100
    o.ceres.solver_options.function_tolerance = 1e-6
    cfg = pycolmap.BundleAdjustmentConfig()
    for i in rec.reg_image_ids():
        cfg.add_image(i)
    cfg.set_constant_rig_from_world_pose(min(rec.reg_frame_ids()))
    return str(pycolmap.create_default_bundle_adjuster(o, cfg, rec).solve().termination_type).split(".")[-1]


def main():
    ap = argparse.ArgumentParser()
    for k in ("db", "rec", "start", "out"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    ap.add_argument("--cutoff", type=float, nargs="+", default=[0, 2, float("inf")], help="seconds; one result per value")
    ap.add_argument("--rounds", type=int, default=1, help="triangulation and bundle adjustment rounds")
    ap.add_argument("--calibrate-only", action="store_true")
    a = ap.parse_args()
    tf, times = C.load_timestamps(a.rec / "timestamps.csv")
    unit = 1000.0 if np.median(np.diff(tf)) > 1 else 1.0
    imu = np.loadtxt(a.rec / "imu.csv", delimiter=",", skiprows=1)
    at, t, w = (np.asarray(tf, float) - tf[0]) / unit, (imu[:, 0] - tf[0]) / unit, np.radians(imu[:, 4:7])
    T0 = C.load_trajectory(a.start)[1]
    vis = R.from_matrix(T0[:, :3, :3])
    g, p = calibrate(t, w, at, vis)
    M = p[3:12].reshape(3, 3)
    u, s, vt = np.linalg.svd(M)
    rel = lambda q, d: q[:-d].inv() * q[d:]
    info = {"bias_deg_s": np.degrees(p[:3]).round(4).tolist(), "axis_scales": s.round(5).tolist(), "time_offset_ms": round(1000 * float(p[12]), 2),
            "images_vs_gyro_deg_rms": {f"{d / 30:.1f}s": round(float(np.degrees(np.sqrt((((rel(vis, d).inv() * rel(g, d)).magnitude()) ** 2).mean()))), 4) for d in SPANS}}
    print(info, flush=True)
    if a.calibrate_only:
        return
    for cut in a.cutoff:
        t0, out = time.time(), a.out.with_name(f"{a.out.name}_{cut:g}s")
        T = T0.copy()
        T[:, :3, :3] = fuse(g, vis, cut * 30).as_matrix()
        change = float(np.degrees(np.sqrt(((R.from_matrix(T[:, :3, :3]).inv() * vis).magnitude() ** 2).mean())))
        rec = B.load_empty(a.db)
        B.set_poses(rec, T)
        stages = []
        for k in range(a.rounds):  # a second round triangulates with the corrected positions
            rec = B.retriangulate(rec, a.db)
            stages.append({"round": k + 1, "ba": position_bundle(rec), "dropped": B.drop_outliers(rec), "ba2": position_bundle(rec), **B.summary(rec)})
        E = B.left_poses(rec, len(T))
        B.write_outputs(out, times, E)
        (out / "report.json").write_text(json.dumps({"cutoff_s": str(cut), "rotation_change_deg_rms": change, "gyro": info, "stages": stages, "runtime_s": round(time.time() - t0, 1)}, indent=2))
        print(f"cutoff {cut:g} s: rotations changed by {change:.4f} deg RMS, median point error {stages[-1]['median_point_reproj_px']} px, observations {stages[-1]['observations']}, {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
