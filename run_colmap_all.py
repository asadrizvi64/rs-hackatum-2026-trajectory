#!/usr/bin/env python3
"""Run colmap_pipeline.py over recordings one at a time (disk-safe), then score and package.

    python run_colmap_all.py --data D:\\dataset --work D:\\work --calib calib.json --order hidden-first

  --order hidden-first   process seq11-20 (scored) BEFORE the GT recordings: a valid submission exists early
  --only seq01,seq11     subset
  --jpg                  smaller frames if disk is tight
Each sequence: frames -> COLMAP -> trajectory -> frames deleted. A per-sequence line goes to
<work>/runs.csv (time, registered %, longest gap, score if GT). Re-running skips finished sequences.
"""
import argparse
import csv
import json
import subprocess
import sys
import time
from pathlib import Path

KIT = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--calib", type=Path)
    ap.add_argument("--order", choices=["hidden-first", "gt-first"], default="hidden-first")
    ap.add_argument("--only", default="")
    ap.add_argument("--jpg", action="store_true")
    ap.add_argument("--extra", default="", help="extra args for colmap_pipeline.py, quoted")
    ap.add_argument("--team", default="", help="if set, build submission_task1_<team>.zip at the end")
    a = ap.parse_args()

    seqs = sorted(p for p in a.data.iterdir() if (p / "timestamps.csv").exists())
    if a.only:
        keep = set(a.only.split(","))
        seqs = [s for s in seqs if s.name in keep]
    has_gt = lambda s: (s / "trajectory.txt").exists()
    seqs.sort(key=lambda s: (has_gt(s) if a.order == "hidden-first" else not has_gt(s), s.name))
    submit = a.work / "submit"
    log = a.work / "runs.csv"
    a.work.mkdir(parents=True, exist_ok=True)
    new = not log.exists()
    with open(log, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["seq", "gt", "seconds", "registered_pct", "gaps", "longest_gap_frames", "score_mm", "rot_deg", "sim3_scale"])
        for s in seqs:
            out = submit / s.name / "trajectory.txt"
            if out.exists():
                print(f"skip {s.name} (done)")
                continue
            cmd = [sys.executable, str(KIT / "colmap_pipeline.py"), str(s), str(a.work / "tmp" / s.name), "--out", str(out)]
            if a.calib:
                cmd += ["--calib", str(a.calib)]
            if a.jpg:
                cmd.append("--jpg")
            cmd += a.extra.split()
            print(f"\n===== {s.name} ({'GT' if has_gt(s) else 'scored'})")
            t0 = time.time()
            rc = subprocess.call(cmd)
            dt = round(time.time() - t0, 1)
            rep_path = a.work / "tmp" / s.name / "report.json"
            rep = json.loads(rep_path.read_text()) if rep_path.exists() else {}
            sc = {}
            if rc == 0 and has_gt(s):
                sys.path.insert(0, str(KIT))
                from evaluate import score
                r = score(s / "trajectory.txt", out)
                sc = {"score_mm": round(r["score_m"] * 1000, 3), "rot_deg": round(r["score_rot_deg"], 3),
                      "sim3_scale": round(r["sim3_scale"], 5)}
                print(f"  SCORE {sc['score_mm']} mm  rot {sc['rot_deg']} deg  sim3 scale {sc['sim3_scale']}")
            lg = rep.get("longest_gap") or {}
            w.writerow([s.name, has_gt(s), dt, rep.get("registered_pct"), rep.get("gaps"), lg.get("frames", 0),
                        sc.get("score_mm"), sc.get("rot_deg"), sc.get("sim3_scale")])
            f.flush()
            if rc != 0:
                print(f"  !!! pipeline failed on {s.name} (exit {rc})")
    print(f"\nlog: {log}")
    if a.team:
        subprocess.call([sys.executable, str(KIT / "make_submission.py"), "--team", a.team, "--data", str(a.data),
                         "--submit-root", str(submit), "--out-dir", str(a.work)] + (["--calib", str(a.calib)] if a.calib else []))


if __name__ == "__main__":
    main()
