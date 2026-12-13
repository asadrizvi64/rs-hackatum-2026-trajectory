#!/usr/bin/env python3
"""Score the final test. Written and tested before the freeze, so no rule is chosen after seeing a result.

    python vggt_bench/final_score.py --runs runs/final --data data --out results/final_test

It refuses to start until every recording has finished (or failed), and only then opens the references.
Sections 1, 6, 7, 8 and 12 of docs/PREREG_VGGT.md. Writes <out>.json and <out>.md.

  1. official scores of all five methods, failures included
  2. comparisons F1 to F3 and H6, plus H1 and H2, on the five fresh recordings
  3. the 1 mm requirement, judged on its own
  4. diagnostics that use the reference (scale, frames 45 and later, flagged reference jumps)
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "vggt_bench")]
import common as C  # noqa: E402
import evaluate as E  # noqa: E402
from ref_scorer import score as ref_score  # noqa: E402

HISTORICAL, FRESH = ["seq02", "seq04"], ["seq05", "seq07", "seq08", "seq09", "seq10"]
METHODS = ["C0", "C1", "B3", "B3_plain", "B3_scene"]
RULES = {  # old, new, limit in mm
    "F1": ("C0", "B3", 0.08, "new backend against the present one"),
    "F2": ("B3_plain", "B3_scene", 0.025, "scale through the shared scene against one fixed factor"),
    "F3": ("C1", "B3_scene", 0.08, "new method against the present best"),
    "H6": ("C0", "C1", 0.08, "repair and fixed scale carry over to new recordings"),
}
REQUIREMENT_MM = 1.0
FIRST = 45  # diagnostic only


def run_time(rep, method):
    """Seconds of the steps a method needs. C0 to C1 and B3 to B3_scene share work, so the rows do not add up."""
    s, c = rep["steps_s"], rep.get("c0", {}).get("timing_s", {})
    try:
        if method in ("C0", "C1"):
            return round(s["C0"] + (s["C1"] if method == "C1" else 0), 1)
        front = sum(c[k] for k in ("decode", "features", "rig", "matching"))
        return round(front + s["B3_start"] + s["B3"] + (s["scene_scale"] if method == "B3_scene" else 0), 1)
    except KeyError:
        return None


def registered_only(run, method, dst):
    """The official score must see missing poses as missing. C0 and C1 fill them, so the filled ones are removed."""
    lines = [x for x in (run / f"{method}.txt").read_text().splitlines() if x.strip() and not x.startswith("#")]
    if method in ("C0", "C1"):
        gone = {float(x) for x in (run / "interpolated_frames.txt").read_text().split()}
        lines = [x for x in lines if float(x.split()[0]) not in gone]
    dst.write_text("\n".join(lines) + "\n")
    return len(lines)


def rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


def relative_mm(Tg, Te, d):
    err = C.inv(C.inv(Tg[:-d]) @ Tg[d:]) @ (C.inv(Te[:-d]) @ Te[d:])
    return 1000 * np.linalg.norm(err[:, :3, 3], axis=1)


def score_one(ref, est):
    off, ind = E.score(ref, est), ref_score(ref, est)
    for x, y in ((1000 * off["ate_se3"]["rmse_m"], ind["pos_rmse_mm"]), (off["ate_se3"]["rot_rmse_deg"], ind["rot_rmse_deg"])):
        assert abs(x - y) < 1e-6, f"the two scorers disagree on {est}: {x} and {y}"
    tg, Tg, _ = C.load_trajectory(ref)
    te, Te, _ = C.load_trajectory(est)
    tg = tg.astype(float)
    Te = Te[E.associate_carry_forward(tg, C.to_ms(te, tg), 5.0)[1]]
    pg, pe = Tg[FIRST:, :3, 3], Te[FIRST:, :3, 3]
    _, Q, t = E.umeyama(pe, pg, False)
    se3, sim3 = 1000 * off["ate_se3"]["rmse_m"], 1000 * off["ate_sim3"]["rmse_m"]
    return dict(
        pos_rmse_mm=se3, pos_median_mm=1000 * off["ate_se3"]["median_m"], pos_p95_mm=float(ind["pos_p95_mm"]), pos_max_mm=float(ind["pos_max_mm"]),
        rot_rmse_deg=off["ate_se3"]["rot_rmse_deg"], reference_poses=off["gt_poses"], carried_forward=off["carried_forward"], coverage_pct=100 * off["coverage"],
        rpe_mm={str(d): rms(relative_mm(Tg, Te, d)) for d in (1, 5, 15, 30)}, worst_second_mm=float(relative_mm(Tg, Te, 30).max()),
        diag_best_scale=off["sim3_scale"], diag_rmse_perfect_scale_mm=sim3, diag_scale_share_of_squared_error=1 - sim3 ** 2 / se3 ** 2,
        diag_rmse_after_frame_45_mm=1000 * rms(np.linalg.norm(pe @ Q.T + t - pg, axis=1)))


def jumps(rec, est):
    """Section 8: frames where the reference turns differently from the gyroscope while C0 and the gyroscope agree."""
    from gyro_rotation import calibrate
    times, Tg, _ = C.load_trajectory(rec / "trajectory.txt")
    te, Te, _ = C.load_trajectory(est)
    tf = times.astype(float)
    Te = Te[E.associate_carry_forward(tf, C.to_ms(te, tf), 5.0)[1]]
    unit = 1000.0 if np.median(np.diff(tf)) > 1 else 1.0
    imu = np.loadtxt(rec / "imu.csv", delimiter=",", skiprows=1)
    ref, vis = R.from_matrix(Tg[:, :3, :3]), R.from_matrix(Te[:, :3, :3])
    gyro, _ = calibrate((imu[:, 0] - tf[0]) / unit, np.radians(imu[:, 4:7]), (tf - tf[0]) / unit, vis)
    step = lambda q: q[:-1].inv() * q[1:]
    diff = lambda q: np.degrees((step(q).inv() * step(gyro)).magnitude())
    dr, dv = diff(ref), diff(vis)
    limit = max(0.3, 6 * float(np.median(dr)))
    hit = np.flatnonzero((dr > limit) & (dv <= limit))
    out = np.zeros(len(tf), bool)
    for k in hit:
        out[k:k + 2] = True
    if len(hit):  # rotation offset of the shorter side, measured against the longer side
        for k in (hit.min(), hit.max()):
            before, after = np.arange(len(tf)) <= k, np.arange(len(tf)) > k
            short, long = (before, after) if before.sum() < after.sum() else (after, before)
            world = (ref[long] * vis[long].inv()).mean()
            if float(np.degrees(((ref[short] * vis[short].inv()).mean() * world.inv()).magnitude())) > 0.5:
                out |= short
    res = dict(limit_deg=limit, jump_steps=hit.tolist(), frames_left_out=int(out.sum()))
    if out.any():
        with tempfile.TemporaryDirectory() as td:
            ref_f, est_f = Path(td) / "ref.txt", Path(td) / "est.txt"
            keep = np.flatnonzero(~out)
            C.write_trajectory(ref_f, [times[i] for i in keep], Tg[keep])
            C.write_trajectory(est_f, [times[i] for i in keep], Te[keep])
            s = E.score(ref_f, est_f)
        res |= dict(pos_rmse_mm_without=1000 * s["ate_se3"]["rmse_m"], rot_rmse_deg_without=s["ate_se3"]["rot_rmse_deg"])
    return res


def compare(rows, old, new, limit, recs):
    """The rule of section 1. A missing score of the new method counts as a loss."""
    gain = {}
    for r in recs:
        a, b = rows[r][old].get("pos_rmse_mm"), rows[r][new].get("pos_rmse_mm")
        gain[r] = None if a is None or b is None else a - b
    known = [g for g in gain.values() if g is not None]
    wins, mean = sum(g > 0 for g in known), float(np.mean(known)) if known else None
    lost = sum(rows[r][new].get("pos_rmse_mm") is None for r in recs)
    if known and not lost and wins >= 4 and mean > limit:
        verdict = "supported"
    elif not known or mean <= 0 or wins <= 2:
        verdict = "not supported"
    else:
        verdict = "inconclusive"
    return dict(old=old, new=new, limit_mm=limit, gain_mm=gain, improved=wins, of=len(recs), mean_gain_mm=mean, verdict=verdict)


def table(head, body):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(r) + " |" for r in body])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True, help="path without extension")
    a = ap.parse_args()
    recs, rep = HISTORICAL + FRESH, {}
    for r in recs:  # no reference is opened before this loop has passed
        f = a.runs / r / "final_report.json"
        if not f.exists() or json.loads(f.read_text())["status"] == "running":
            sys.exit(f"{r} has not finished. No reference was opened.")
        rep[r] = json.loads(f.read_text())
    assert len({json.dumps([x["commit"], x["anchors"], x["uncommitted_changes"]]) for x in rep.values()}) == 1, "the recordings were not run with one configuration"

    rows, jump = {}, {}
    with tempfile.TemporaryDirectory() as td:
        for r in recs:
            rows[r], s = {}, rep[r].get("scene_scale", {})
            for m in METHODS:
                row = rows[r][m] = dict(status="ok", runtime_s=run_time(rep[r], m))
                est = Path(td) / f"{r}_{m}.txt"
                try:
                    row["poses"] = registered_only(a.runs / r, m, est)
                    row |= score_one(a.data / r / "trajectory.txt", est)
                    if m.startswith("B3_"):
                        row["factor"] = s["plain_factor"] if m == "B3_plain" else s["factor"]
                        row["factor_source"] = "fixed" if m == "B3_plain" else s["source"]
                except (FileNotFoundError, ValueError, IndexError) as e:
                    row.update(status=f"failed ({rep[r]['status']}; {type(e).__name__})")
            if rows[r]["C0"]["status"] == "ok":
                jump[r] = jumps(a.data / r, Path(td) / f"{r}_C0.txt")

    tests = {k: compare(rows, *v[:3], FRESH) | dict(claim=v[3]) for k, v in RULES.items()}
    share = {r: rows[r]["C0"].get("diag_scale_share_of_squared_error") for r in FRESH}
    n = sum(x is not None and x >= 0.25 for x in share.values())
    tests["H1"] = dict(claim="global scale is at least 25% of the squared error of C0 in 3 of 5", share=share, verdict="supported" if n >= 3 else "not supported")
    h2 = {}
    for r in FRESH:
        if jump.get(r, {}).get("jump_steps"):
            c, j = rows[r]["C0"], jump[r]
            h2[r] = dict(position_pct=100 * (1 - j["pos_rmse_mm_without"] / c["pos_rmse_mm"]), orientation_pct=100 * (1 - j["rot_rmse_deg_without"] / c["rot_rmse_deg"]))
    tests["H2"] = dict(claim="reference jumps affect orientation more than position", reduction=h2,
                       verdict="no fresh recording has a flagged jump" if not h2 else "supported" if all(x["orientation_pct"] > x["position_pct"] for x in h2.values()) else "not supported")

    need = {}
    for m in METHODS:
        below = [r for r in recs if (rows[r][m].get("pos_rmse_mm") or 9e9) < REQUIREMENT_MM]
        need[m] = dict(below=below, fresh=sum(r in FRESH for r in below), of_fresh=len(FRESH), all=len(below), of_all=len(recs), met=len(below) == len(recs))

    mean = {m: {g: ({k: float(np.mean([rows[r][m][k] for r in rs])) for k in ("pos_rmse_mm", "rot_rmse_deg", "pos_p95_mm", "coverage_pct", "runtime_s", "diag_rmse_perfect_scale_mm")}
                    if all(rows[r][m]["status"] == "ok" for r in rs) else None) for g, rs in (("fresh", FRESH), ("all", recs))} for m in METHODS}
    res = dict(commit=rep[recs[0]]["commit"], anchors=rep[recs[0]]["anchors"], scores=rows, mean=mean, comparisons=tests, requirement_1mm=need, reference_jumps=jump,
               scene_scale={r: rep[r].get("scene_scale") for r in recs})
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.with_suffix(".json").write_text(json.dumps(res, indent=2) + "\n")

    num = lambda row, k, f: "failed" if row["status"] != "ok" else format(row[k], f)
    part = []
    for title, k, f in (("Position RMSE, mm (official score)", "pos_rmse_mm", ".3f"), ("Orientation RMSE, deg", "rot_rmse_deg", ".3f"), ("P95 position error, mm", "pos_p95_mm", ".2f"),
                        ("Frames with an estimated pose, %", "coverage_pct", ".1f"), ("Runtime, s", "runtime_s", ".0f"), ("Diagnostic: position RMSE with the recording's own best scale, mm", "diag_rmse_perfect_scale_mm", ".3f"),
                        ("Diagnostic: position RMSE of frames 45 and later, aligned again, mm", "diag_rmse_after_frame_45_mm", ".3f")):
        body = [[m] + [num(rows[r][m], k, f) for r in recs] + [format(mean[m]["fresh"][k], f) if mean[m]["fresh"] and k in mean[m]["fresh"] else
                (format(np.mean([rows[r][m][k] for r in FRESH]), f) if all(rows[r][m]["status"] == "ok" for r in FRESH) else "-")] for m in METHODS]
        part.append(f"**{title}**\n\n" + table(["Method"] + recs + ["mean of 5 fresh"], body))
    part.append("**Scale factor of B3_scene**\n\n" + table(["Recording", "Source", "Factor", "Best factor (uses the reference)", "Off by, %", "Plain factor off by, %"], [
        [r, s["source"], f"{s['factor']:.5f}", f"{b:.5f}", f"{100 * (s['factor'] / b - 1):+.2f}", f"{100 * (s['plain_factor'] / b - 1):+.2f}"]
        for r in recs if rows[r]["B3_scene"]["status"] == "ok" for s, b in [(rep[r]["scene_scale"], rows[r]["B3"]["diag_best_scale"])]]))
    part.append("**Comparisons on the five fresh recordings**\n\n" + table(["ID", "New vs old", "Improved", "Mean gain, mm", "Limit, mm", "Verdict"], [
        [k, f"{t['new']} vs {t['old']}", f"{t['improved']} of {t['of']}", "-" if t["mean_gain_mm"] is None else f"{t['mean_gain_mm']:+.3f}", f"{t['limit_mm']}", t["verdict"]] for k, t in tests.items() if k in RULES]))
    part.append("**H1:** " + tests["H1"]["verdict"] + ". **H2:** " + tests["H2"]["verdict"] + ".")
    part.append("**1 mm requirement (official score below 1 mm on every recording)**\n\n" + table(["Method", "Fresh", "All seven", "Met"], [
        [m, f"{x['fresh']} of {x['of_fresh']}", f"{x['all']} of {x['of_all']}", "yes" if x["met"] else "no"] for m, x in need.items()]))
    part.append("**Flagged reference jumps (seen by C0 and the gyroscope)**\n\n" + table(["Recording", "Steps", "Frames left out", "C0 position RMSE without them, mm", "C0 orientation RMSE without them, deg"], [
        [r, ", ".join(map(str, j["jump_steps"][:8])) or "none", str(j["frames_left_out"])] + ([f"{j['pos_rmse_mm_without']:.3f}", f"{j['rot_rmse_deg_without']:.3f}"] if j["frames_left_out"] else ["-", "-"]) for r, j in jump.items()]))
    a.out.with_suffix(".md").write_text("\n\n".join(part) + "\n", encoding="utf-8")
    print("\n\n".join(part))


if __name__ == "__main__":
    main()
