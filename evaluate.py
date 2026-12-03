#!/usr/bin/env python3
"""Score trajectories against GT the way the organisers do - single pair or a whole folder.

OFFICIAL RULES (confirmed by organisers):
  * missing poses are filled by carrying the last pose forward, BEFORE alignment
  * one rigid SE(3) transform per recording, fitted on positions over all frames
  * NO scale correction - trajectories must be metric
  * the same alignment rotation is applied to the quaternions, then angular error is computed
=> the 'SCORE' column below (ate_se3 with carry-forward) is the number that counts.
   'none' and 'sim3' are diagnostics only (sim3 scale != 1 => you are losing points to scale).


    python evaluate.py --gt data/seq_01/trajectory.txt --est submit/seq_01/trajectory.txt --plot seq01.png
    python evaluate.py --gt-root data --est-root submit          # every seq that has both files

ATE is reported under three alignments because we don't know the organisers' choice yet:
    none  - raw (matters if they don't align: your frame 0 must equal theirs)
    se3   - best rigid alignment (Umeyama, no scale)  <- most likely "ATE"
    sim3  - rigid + scale (scale != 1 reveals a metric-scale problem)
RPE over --rpe-frames (default 30 = 1 s) measures local drift and is alignment-free.
No dependency on evo; numbers match evo_ape/evo_rpe definitions (translation RMSE).
"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

import common as C


def umeyama(src, dst, with_scale):
    """Find s,R,t minimising ||dst - (s R src + t)||^2."""
    mu_s, mu_d = src.mean(0), dst.mean(0)
    xs, xd = src - mu_s, dst - mu_d
    S = xd.T @ xs / len(src)
    U, D, Vt = np.linalg.svd(S)
    E = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        E[2, 2] = -1
    Rm = U @ E @ Vt
    s = (np.trace(np.diag(D) @ E) / xs.var(0).sum()) if with_scale else 1.0
    return s, Rm, mu_d - s * Rm @ mu_s


def associate_carry_forward(t_gt, t_est, tol_ms):
    """Official: every GT frame gets the latest estimate at or before it (within tol).
    Frames before the first estimate get the first estimate (nothing to carry yet)."""
    j = np.searchsorted(t_est, t_gt + tol_ms, side="right") - 1
    before_first = j < 0
    j = np.clip(j, 0, len(t_est) - 1)
    filled = (np.abs(t_est[j] - t_gt) > tol_ms) | before_first
    return np.arange(len(t_gt)), j, filled


def score(gt_path, est_path, gt_quat="xyzw", tol_ms=5.0, rpe_frames=30):
    tg_raw, Tg, _ = C.load_trajectory(gt_path, gt_quat)
    te_raw, Te, _ = C.load_trajectory(est_path)
    tg = tg_raw.astype(float)
    te = C.to_ms(te_raw, tg)
    ig, ie, filled = associate_carry_forward(tg, te, tol_ms)
    Tg, Te = Tg[ig], Te[ie]
    res = {"gt_poses": int(len(tg)), "carried_forward": int(filled.sum()),
           "coverage": float(1 - filled.mean())}
    pg, pe = Tg[:, :3, 3], Te[:, :3, 3]
    for mode in ("none", "se3", "sim3"):
        if mode == "none":
            s, Rm, t = 1.0, np.eye(3), np.zeros(3)
        else:
            s, Rm, t = umeyama(pe, pg, mode == "sim3")
        pa = s * pe @ Rm.T + t
        err = np.linalg.norm(pa - pg, axis=1)
        Ra = R.from_matrix(Rm) * R.from_matrix(Te[:, :3, :3])
        rerr = np.degrees((R.from_matrix(Tg[:, :3, :3]).inv() * Ra).magnitude())
        res[f"ate_{mode}"] = {"rmse_m": float(np.sqrt(np.mean(err ** 2))), "mean_m": float(err.mean()),
                              "median_m": float(np.median(err)), "max_m": float(err.max()),
                              "rot_rmse_deg": float(np.sqrt(np.mean(rerr ** 2)))}
        if mode == "sim3":
            res["sim3_scale"] = float(s)
        if mode == "se3":
            res["_aligned_se3"] = pa
            res["score_m"] = res["ate_se3"]["rmse_m"]
            res["score_rot_deg"] = res["ate_se3"]["rot_rmse_deg"]
            k = int(np.argmax(err))
            res["worst_frame"] = {"index": k, "t": float(tg[ig[k]]), "err_m": float(err[k])}
    d = rpe_frames
    if len(Tg) > d:
        Eg = C.inv(Tg[:-d]) @ Tg[d:]
        Ee = C.inv(Te[:-d]) @ Te[d:]
        E = C.inv(Eg) @ Ee
        tr = np.linalg.norm(E[:, :3, 3], axis=1)
        rr = np.degrees(R.from_matrix(E[:, :3, :3]).magnitude())
        res["rpe"] = {"delta_frames": d, "trans_rmse_m": float(np.sqrt(np.mean(tr ** 2))),
                      "rot_rmse_deg": float(np.sqrt(np.mean(rr ** 2)))}
    res["_gt"] = pg
    return res


def plot(res, path, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    g, e = res["_gt"], res["_aligned_se3"]
    fig, ax = plt.subplots(1, 3, figsize=(15, 4.5))
    for k, (i, j) in enumerate([(0, 1), (0, 2), (1, 2)]):
        ax[k].plot(g[:, i], g[:, j], "k-", lw=1.5, label="GT")
        ax[k].plot(e[:, i], e[:, j], "-", color="#d1495b", lw=1, label="est (SE3-aligned)")
        ax[k].set_xlabel("xyz"[i] + " [m]"); ax[k].set_ylabel("xyz"[j] + " [m]"); ax[k].axis("equal")
    ax[0].legend()
    fig.suptitle(f"{title}  ATE(se3)={res['ate_se3']['rmse_m']:.3f} m")
    fig.tight_layout(); fig.savefig(path, dpi=110); plt.close(fig)


def fmt(name, r):
    s = (f"{name:<14} SCORE {r['score_m']:7.4f} m  rot {r['score_rot_deg']:5.2f} deg | cov {100*r['coverage']:5.1f}% "
         f"| diag: sim3 {r['ate_sim3']['rmse_m']:.4f} (scale {r['sim3_scale']:.4f})")
    if "rpe" in r:
        s += f" | RPE {r['rpe']['trans_rmse_m']:.3f} m, {r['rpe']['rot_rmse_deg']:.2f} deg"
    s += f" | worst frame {r['worst_frame']['index']} ({r['worst_frame']['err_m']:.3f} m)"
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gt", type=Path); ap.add_argument("--est", type=Path)
    ap.add_argument("--gt-root", type=Path); ap.add_argument("--est-root", type=Path)
    ap.add_argument("--est-name", default="trajectory.txt", help="file name inside each est-root/<seq>/")
    ap.add_argument("--gt-quat-order", default="xyzw", choices=["xyzw", "wxyz"])
    ap.add_argument("--tol-ms", type=float, default=5.0)
    ap.add_argument("--rpe-frames", type=int, default=30)
    ap.add_argument("--plot", type=Path, help="png (single) or folder (batch)")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()

    pairs = []
    if a.gt and a.est:
        pairs = [(a.est.parent.name or "seq", a.gt, a.est)]
    elif a.gt_root and a.est_root:
        for g in sorted(a.gt_root.glob("*/trajectory.txt")):
            e = a.est_root / g.parent.name / a.est_name
            if e.exists():
                pairs.append((g.parent.name, g, e))
            else:
                print(f"missing estimate for {g.parent.name}")
    else:
        ap.error("give --gt/--est or --gt-root/--est-root")

    allres = {}
    for name, g, e in pairs:
        r = score(g, e, a.gt_quat_order, a.tol_ms, a.rpe_frames)
        print(fmt(name, r))
        if a.plot:
            p = a.plot if len(pairs) == 1 and a.plot.suffix else (a.plot / f"{name}.png")
            p.parent.mkdir(parents=True, exist_ok=True)
            plot(r, p, name)
        allres[name] = {k: v for k, v in r.items() if not k.startswith("_")}
    if len(allres) > 1:
        sc = np.array([v["score_m"] for v in allres.values()])
        rot = np.array([v["score_rot_deg"] for v in allres.values()])
        sca = np.array([v["sim3_scale"] for v in allres.values()])
        print(f"{'MEAN':<14} SCORE {sc.mean():7.4f} m  rot {rot.mean():5.2f} deg | worst seq "
              f"{list(allres)[int(sc.argmax())]} ({sc.max():.4f} m) | sim3 scale {sca.mean():.4f} +/- {sca.std():.4f}")
    if a.json:
        a.json.write_text(json.dumps(allres, indent=2))


if __name__ == "__main__":
    main()
