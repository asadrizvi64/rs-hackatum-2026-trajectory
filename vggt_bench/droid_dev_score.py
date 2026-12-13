#!/usr/bin/env python3
"""Score E2 by the rules written in docs/E2_DROID_DEV.md before any run.

    python vggt_bench/droid_dev_score.py --data data --runs methods.json --out results/droid_dev/scores

methods.json: {"seq01": {"DROID": [three trajectories], "B3": [...], "C0": [...]}, ...}
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import common as C  # noqa: E402
import evaluate as E  # noqa: E402
from ref_scorer import score as ref_score  # noqa: E402

SEQS, METHODS = ("seq01", "seq03", "seq06"), ("DROID", "B3", "C0")
REQUIREMENT_MM, LIMIT_MM, FIRST = 1.0, 0.08, 45


def residuals(ref, est, scale=False, first=0):
    """Error vectors in mm after alignment to the reference, missing poses carried forward."""
    tg, Tg, _ = C.load_trajectory(ref)
    te, Te, _ = C.load_trajectory(est)
    tg = tg.astype(float)
    pg, pe = Tg[first:, :3, 3], Te[E.associate_carry_forward(tg, C.to_ms(te, tg), 5.0)[1]][first:, :3, 3]
    s, Q, t = E.umeyama(pe, pg, scale)
    return 1000 * (s * pe @ Q.T + t - pg)


def rms(e):
    return float(np.sqrt((e ** 2).sum(1).mean()))


def score(ref, est):
    s, r = E.score(ref, est), ref_score(ref, est)
    mm = 1000 * s["ate_se3"]["rmse_m"]
    assert abs(mm - r["pos_rmse_mm"]) < 1e-6 and abs(s["ate_se3"]["rot_rmse_deg"] - r["rot_rmse_deg"]) < 1e-6 and abs(mm - rms(residuals(ref, est))) < 1e-6
    return dict(rmse_mm=mm, p95_mm=float(r["pos_p95_mm"]), rot_deg=s["ate_se3"]["rot_rmse_deg"], native_poses=sum(1 for x in open(est) if x.strip() and not x.startswith("#")),
                requested_poses=s["gt_poses"], filled_by_scorer=s["carried_forward"], diag_scale=s["sim3_scale"], diag_rmse_best_scale_mm=1000 * s["ate_sim3"]["rmse_m"],
                diag_rmse_after_frame_45_mm=rms(residuals(ref, est, first=FIRST)))


def shared(ref, a, b, scale):
    """Common part of the errors of two paths: mean product of the error vectors. Upper limit for the reference."""
    ea, eb = residuals(ref, a, scale), residuals(ref, b, scale)
    common = float((ea * eb).sum(1).mean())
    root = lambda v: float(np.sign(v) * np.sqrt(abs(v)))
    return dict(common_mm=root(common), own_first_mm=root((ea ** 2).sum(1).mean() - common), own_second_mm=root((eb ** 2).sum(1).mean() - common), between_the_two_mm=rms(ea - eb))


def compare(new, old):
    gain = float(np.median(old) - np.median(new))
    if max(new) < min(old) and gain > LIMIT_MM:
        return "better", gain
    if min(new) > max(old) and -gain > LIMIT_MM:
        return "worse", gain
    return "no difference", gain


def verdicts(S):
    V = dict(E2a={}, E2b={})
    for s in S:
        d = S[s]["DROID"]
        failed = len(d) < 3 or any("failed" in r for r in d)
        V["E2a"][s] = bool(not failed and all(r["rmse_mm"] < REQUIREMENT_MM and r["native_poses"] == r["requested_poses"] for r in d))
        V["E2b"][s] = dict(verdict="worse", gain_mm=None, failed=True) if failed else dict(zip(("verdict", "gain_mm"), compare([r["rmse_mm"] for r in d], [r["rmse_mm"] for r in S[s]["B3"]])))
    n = sum(v["verdict"] == "better" for v in V["E2b"].values())
    V["E2c"] = "candidate" if n == len(S) else "mixed" if n else "not better"
    return V


def main():
    ap = argparse.ArgumentParser()
    for k in ("data", "runs", "out"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    a = ap.parse_args()
    runs, S, D = json.loads(a.runs.read_text()), {}, {}
    for s in SEQS:
        ref = a.data / s / "trajectory.txt"
        S[s] = {m: [score(ref, p) if Path(p).exists() else dict(failed="no trajectory") for p in runs[s][m]] for m in METHODS}
        if all("failed" not in r for r in S[s]["DROID"]):
            D[s] = {k: shared(ref, runs[s]["DROID"][0], runs[s]["B3"][0], k == "best_scale_each") for k in ("rigid", "best_scale_each")}
    V = verdicts(S)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.with_suffix(".json").write_text(json.dumps(dict(runs=S, diag_common_error_DROID_B3=D, verdicts=V), indent=1) + "\n")
    keys = (("rmse_mm", 3), ("p95_mm", 2), ("rot_deg", 3), ("diag_scale", 4), ("diag_rmse_best_scale_mm", 3), ("diag_rmse_after_frame_45_mm", 3))
    print("| Recording | Method | Position RMSE, mm, every run | Median | P95, mm | Orientation, deg | Best scale | RMSE with it, mm | RMSE frames 45+, mm | Poses |\n|---|---|---|---|---|---|---|---|---|---|")
    for s in SEQS:
        for m in METHODS:
            ok = [r for r in S[s][m] if "failed" not in r]
            each = " / ".join("failed" if "failed" in r else f"{r['rmse_mm']:.3f}" for r in S[s][m])
            print(f"| {s} | {m} | {each} | " + (" | ".join(f"{np.median([r[k] for r in ok]):.{d}f}" for k, d in keys) if ok else " | ".join("-" * len(keys))) + f" | {' / '.join(str(r.get('native_poses', 0)) for r in S[s][m])} |")
    print("\n" + json.dumps(dict(common_error=D, verdicts=V), indent=1))


if __name__ == "__main__":
    main()
