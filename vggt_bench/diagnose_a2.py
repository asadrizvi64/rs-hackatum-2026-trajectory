#!/usr/bin/env python3
"""DEVELOPMENT-ONLY diagnostics that USE GROUND TRUTH: where does the A2 error come from? Never a result.

    python vggt_bench/diagnose_a2.py --pred seq01_w128.npz --rec data/seq01 --out diag.json

D0 A2 as it is.  D1 every window aligned to the truth with SE(3), then blended.  D2 the same with Sim(3).
D3 A2 with the true window rotations, its own window positions.  D4 A2 with the true window positions, its own rotations.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R
from scipy.stats import spearmanr

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import common as C  # noqa: E402
from vggt_align import Window, blend, chain, joint, umeyama  # noqa: E402


def rms(e):
    return float(1000 * np.sqrt((e ** 2).sum(1).mean()))


def scores(pos, rot, gt, gq):
    g, t, _ = umeyama(pos, gt, False)
    g3, t3, s = umeyama(pos, gt, True)
    return {"se3_rmse_mm": round(rms(g.apply(pos) + t - gt), 3), "sim3_rmse_mm": round(rms(s * g3.apply(pos) + t3 - gt), 3),
            "rot_rmse_deg": round(float(np.degrees(np.sqrt((((g * rot).inv() * gq).magnitude() ** 2).mean()))), 3)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", type=Path, required=True)
    ap.add_argument("--rec", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    z = np.load(a.pred)
    baseline = float(np.linalg.norm(C.parse_calibration(a.rec / "calibration.json").T_left_right[:3, 3]))
    T = C.load_trajectory(a.rec / "trajectory.txt")[1]
    gt, gq = T[:, :3, 3], R.from_matrix(T[:, :3, :3])
    n = len(gt)
    raw = [Window(s, e) for s, e in zip(z["starts"], z["extrinsics_w2c"][0])]
    metric = [w.moved(R.identity(), np.zeros(3), baseline / np.median(w.baselines())) for w in raw]
    a2, info = joint(chain(metric, with_scale=False), baseline)

    out = {"D0 A2": scores(*blend(a2, n), gt, gq)}
    out["D1 every window on truth, SE(3)"] = scores(*blend([w.moved(*umeyama(w.cl, gt[w.frames], False)) for w in metric], n), gt, gq)
    out["D2 every window on truth, Sim(3)"] = scores(*blend([w.moved(*umeyama(w.cl, gt[w.frames], True)) for w in metric], n), gt, gq)
    # put A2 as a whole on the truth, then correct window rotations or window positions only
    p, _ = blend(a2, n)
    g, t, _ = umeyama(p, gt, False)
    placed = [w.moved(g, t) for w in a2]
    d3, d4, rot_err, pos_err = [], [], [], []
    for w in placed:
        r, _, _ = umeyama(w.cl, gt[w.frames], False)
        c, c_true = w.cl.mean(0), gt[w.frames].mean(0)
        d3.append(w.moved(r, c - r.apply(c)))
        d4.append(w.moved(R.identity(), c_true - c))
        rot_err.append(float(np.degrees(r.magnitude())))
        pos_err.append(float(1000 * np.linalg.norm(c_true - c)))
    out["D3 A2 with true window rotations"] = scores(*blend(d3, n), gt, gq)
    out["D4 A2 with true window positions"] = scores(*blend(d4, n), gt, gq)
    d0, d1 = out["D0 A2"]["se3_rmse_mm"], out["D1 every window on truth, SE(3)"]["se3_rmse_mm"]
    out["share of squared A2 error removed by perfect window placement"] = round(1 - d1 ** 2 / d0 ** 2, 3)

    meta = json.loads(str(z["meta"])) if "meta" in z else {}
    width = meta.get("input_shape", [3, 0, 518])[2]  # 518 for VGGT-1B, 640 for VGGT-Omega 512
    calib_f = 370.36944580078125 * width / 960  # calibrated focal length at the network input size
    table = []
    for k, (w, K) in enumerate(zip(metric, z["intrinsics"][0])):
        f, v = w.frames, w.rl.inv().apply(w.cr - w.cl)
        r, t, _ = umeyama(w.cl, gt[f], False)
        r3, t3, s = umeyama(w.cl, gt[f], True)
        g = (gq[f] * w.rl.inv()).mean()
        # 10-frame motion in true camera axes: x right, y down, z forward
        e = gq[f[:-10]].inv().apply((r.apply(w.cl[10:]) - r.apply(w.cl[:-10])) - (gt[f[10:]] - gt[f[:-10]]))
        fx = K[:, 0, 0]
        table.append({
            "window": int(w.start), "focal_px": round(float(np.median(fx)), 1), "focal_error_percent": round(float(100 * (np.median(fx) / calib_f - 1)), 1),
            "focal_spread_px": round(float(fx.std()), 2),
            "baseline_direction_error_deg": round(float(np.median(np.degrees(np.arccos(np.clip(v[:, 0] / np.linalg.norm(v, axis=1), -1, 1))))), 2),
            "left_right_rotation_deg": round(float(np.median(np.degrees((w.rl.inv() * w.rr).magnitude()))), 3),
            "local_scale": round(float(s), 4), "se3_rmse_mm": round(rms(r.apply(w.cl) + t - gt[f]), 2),
            "sim3_rmse_mm": round(rms(s * r3.apply(w.cl) + t3 - gt[f]), 2),
            "rot_rmse_deg": round(float(np.degrees(np.sqrt((((g * w.rl).inv() * gq[f]).magnitude() ** 2).mean()))), 3),
            "tilt_position_vs_rotation_deg": round(float(np.degrees((g.inv() * r).magnitude())), 2),
            "motion_error_xyz_mm_per_10_frames": np.round(1000 * np.sqrt((e ** 2).mean(0)), 2).tolist(),
            "a2_rotation_error_deg": round(rot_err[k], 2), "a2_position_error_mm": round(pos_err[k], 2)})
    out["windows"] = table
    out["rank correlation with window SE(3) error (9 windows, exploratory)"] = {
        c: round(float(spearmanr([x[c] for x in table], [x["se3_rmse_mm"] for x in table])[0]), 2)
        for c in ("focal_error_percent", "focal_spread_px", "baseline_direction_error_deg", "left_right_rotation_deg")}
    out["A2 optimisation"] = info
    a.out.write_text(json.dumps(out, indent=2))
    for k, v in out.items():
        if k == "windows":
            for x in v:
                print("  ", x)
        else:
            print(k, v)


if __name__ == "__main__":
    main()
