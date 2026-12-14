#!/usr/bin/env python3
"""Score E1 by the rules written in docs/E1_ESSIO.md before any run.

    python vggt_bench/essio_score.py --rec rec --droid droid_runs --ours ours --out results/essio/scores

--droid holds <clip>_<run>/trajectory.txt, --ours holds <clip>_<run>/C0.txt and <clip>_<run>/b3/trajectory_registered.txt.
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "vggt_bench")]
import evaluate as E  # noqa: E402
from ref_scorer import score as ref_score  # noqa: E402

CLIPS, METHODS, RUNS = ("Left1Dil", "Left2Dil"), ("DROID", "C0", "B3"), (1, 2, 3)
PUBLISHED = dict(Left1Dil=(0.9, 1.88, 0.6, 1.2), Left2Dil=(4.0, 6.65, 3.0, 5.0))  # mm, deg, accepted range in mm


def poses(a, clip, method, run, td):
    """The trajectory with poses the method estimated. C0 fills gaps, the filled ones are removed."""
    if method == "DROID":
        return a.droid / f"{clip}_{run}/trajectory.txt"
    d = a.ours / f"{clip}_{run}"
    if method == "B3":
        return d / "b3/trajectory_registered.txt"
    gone = {float(x) for x in (d / "interpolated_frames.txt").read_text().split()}
    out = Path(td) / f"{clip}_{run}_C0.txt"
    out.write_text("".join(x + "\n" for x in (d / "C0.txt").read_text().splitlines() if float(x.split()[0]) not in gone))
    return out


def score(ref, est, pairs):
    s, r = E.score(ref, est), ref_score(ref, est)
    assert abs(1000 * s["ate_se3"]["rmse_m"] - r["pos_rmse_mm"]) < 1e-6 and abs(s["ate_se3"]["rot_rmse_deg"] - r["rot_rmse_deg"]) < 1e-6
    fit = 1000 * s["ate_sim3"]["rmse_m"]
    assert fit <= 1000 * s["ate_se3"]["rmse_m"] + 1e-9
    return dict(rmse_mm=1000 * s["ate_se3"]["rmse_m"], rmse_scale_fitted_mm=fit, scale=s["sim3_scale"], rot_deg=s["ate_se3"]["rot_rmse_deg"], p95_mm=float(r["pos_p95_mm"]),
                native_poses=sum(1 for _ in open(est)), requested_poses=pairs, scored_frames=s["gt_poses"], filled_by_scorer=s["carried_forward"])


def main():
    ap = argparse.ArgumentParser()
    for k in ("rec", "droid", "ours", "out"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    a = ap.parse_args()
    S = {}
    with tempfile.TemporaryDirectory() as td:
        for c in CLIPS:
            pairs = json.loads((a.rec / c / "prepare.json").read_text())["pairs"]
            for m in METHODS:
                for k in RUNS:
                    try:
                        S.setdefault(c, {}).setdefault(m, []).append(score(a.rec / c / "trajectory.txt", poses(a, c, m, k, td), pairs))
                    except (FileNotFoundError, IndexError, ValueError) as e:
                        S.setdefault(c, {}).setdefault(m, []).append(dict(failed=type(e).__name__))
    get = lambda c, m, k: [r.get(k) for r in S[c][m]]
    whole = lambda c, m: all("failed" not in r and r["native_poses"] == r["requested_poses"] for r in S[c][m])
    med = {c: {m: {k: float(np.median(get(c, m, k))) for k in ("rmse_mm", "rmse_scale_fitted_mm", "scale", "rot_deg", "p95_mm")} for m in METHODS if not any("failed" in r for r in S[c][m])} for c in CLIPS}
    V = {}
    if "DROID" in med["Left1Dil"]:
        x = get("Left1Dil", "DROID", "rmse_mm")
        V["E1a"] = "unstable" if min(x) < 1 <= max(x) else "yes" if max(x) < 1 and whole("Left1Dil", "DROID") else "no"
    V["E1b"] = {c: bool("DROID" in med[c] and PUBLISHED[c][2] <= med[c]["DROID"]["rmse_scale_fitted_mm"] <= PUBLISHED[c][3]) for c in CLIPS}
    V["E1c"], V["E1d"] = {}, {}
    for c in CLIPS:
        if len(med[c]) < 3:
            continue
        for other in ("C0", "B3"):
            for k in ("rmse_mm", "rmse_scale_fitted_mm"):
                d, o = get(c, "DROID", k), get(c, other, k)
                V["E1c"][f"{c}, DROID against {other}, {k}"] = "DROID" if max(d) < min(o) else other if max(o) < min(d) else "no difference"
        d, b = med[c]["DROID"]["scale"], med[c]["B3"]["scale"]
        V["E1d"][c] = dict(droid=d, b3=b, supported=abs(d / b - 1) < 0.005 and min(abs(d - 1), abs(b - 1)) > 0.01)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.with_suffix(".json").write_text(json.dumps(dict(runs=S, median=med, verdicts=V), indent=1) + "\n")
    f = lambda v, d: "failed" if v is None else f"{v:.{d}f}"
    for c in CLIPS:
        print(f"\n**{c}** (published stereo DROID-SLAM with fitted scale: {PUBLISHED[c][0]} mm, {PUBLISHED[c][1]} deg)\n")
        print("| Method | Position RMSE, mm, runs 1 to 3 | Median | Median with fitted scale | Scale | Orientation, deg | P95, mm | Poses |\n|---|---|---|---|---|---|---|---|")
        for m in METHODS:
            q = med[c].get(m)
            rest = " | ".join([f(q[k], d) for k, d in (("rmse_mm", 3), ("rmse_scale_fitted_mm", 3), ("scale", 4), ("rot_deg", 3), ("p95_mm", 2))]) if q else "- | - | - | - | -"
            print(f"| {m} | {' / '.join(f(v, 3) for v in get(c, m, 'rmse_mm'))} | {rest} | {' / '.join(str(v) for v in get(c, m, 'native_poses'))} |")
    print("\n" + json.dumps(V, indent=1))


if __name__ == "__main__":
    main()
