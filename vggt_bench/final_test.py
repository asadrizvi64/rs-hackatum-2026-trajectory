#!/usr/bin/env python3
"""Run every method of the final test on ONE recording, from the video files, with fixed settings. Never opens a reference.

    python vggt_bench/final_test.py --rec data/seq03 --out runs/final/seq03 --anchors anchors/seq01.npz anchors/seq03.npz anchors/seq06.npz

  C0        present pipeline: fixed-rig global SfM
  C1        C0 + outlier repair + frozen scale 0.99329 (the present v3)
  B3        features and matches of C0, stereo odometry start, stereo-first bundle adjustment
  B3_plain  B3 x mean scale factor of the anchors
  B3_scene  B3 x scale factor through the shared scene (main method)

Every step runs in its own process. A recording is run once; an existing output folder stops the script.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
C0 = ["--max-features", "4096", "--overlap", "8", "--mapper", "global", "--skip-retri"]
C1_SCALE = "0.99329"


def scaled(src, dst, k):
    """Positions times k, everything else unchanged."""
    out = []
    for line in src.read_text().splitlines():
        f = line.split()
        if f and not line.startswith("#"):
            f[1:4] = [f"{float(x) * k:.6f}" for x in f[1:4]]
            out.append(" ".join(f))
    dst.write_text("\n".join(out) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rec", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--anchors", type=Path, nargs="+", required=True)
    a = ap.parse_args()
    a.rec, a.out, a.anchors = a.rec.resolve(), a.out.resolve(), [f.resolve() for f in a.anchors]
    a.out.mkdir(parents=True, exist_ok=False)
    git = lambda *c: subprocess.run(["git", "-C", str(CODE), *c], capture_output=True, text=True).stdout.strip()
    rep = dict(recording=a.rec.name, commit=git("rev-parse", "HEAD"), uncommitted_changes=bool(git("status", "--porcelain", "-uno")),
               anchors={f.stem: hashlib.sha256(f.read_bytes()).hexdigest() for f in a.anchors}, steps_s={}, status="running")

    def step(name, *cmd):
        t0 = time.perf_counter()
        with open(a.out / f"{name}.log", "w", encoding="utf-8") as log:
            code = subprocess.run([sys.executable, *map(str, cmd)], cwd=CODE, stdout=log, stderr=subprocess.STDOUT).returncode
        rep["steps_s"][name] = round(time.perf_counter() - t0, 1)
        rep["status"] = "running" if code == 0 else f"failed in {name}, exit {code}"
        (a.out / "final_report.json").write_text(json.dumps(rep, indent=2))
        print(time.strftime("%H:%M:%S"), name, rep["steps_s"][name], "s, exit", code, flush=True)
        if code:
            sys.exit(1)

    o, db = a.out, a.out / "c0/database.db"
    step("C0", "colmap_pipeline.py", a.rec, o / "c0", "--out", o / "C0.txt", *C0)
    rep["c0"] = json.loads((o / "c0/report.json").read_text())
    if rep["c0"]["db"]["frames"] != rep["c0"]["frames"]:
        rep["status"] = "failed: the rig does not hold every stereo pair"
        (o / "final_report.json").write_text(json.dumps(rep, indent=2))
        sys.exit(rep["status"])
    step("C1", "repair_outliers.py", o / "C0.txt", o / "C1.txt", "--scale", C1_SCALE)
    step("B3_start", "vggt_bench/vo_start.py", "--db", db, "--rec", a.rec, "--out", o / "B3_start.txt")
    step("B3", "vggt_bench/refine_from_poses.py", "--db", db, "--rec", a.rec, "--start", o / "B3_start.txt", "--method", "stereo_first", "--out", o / "b3")
    step("scene_scale", "vggt_bench/scene_scale.py", "apply", "--db", db, "--traj", o / "b3/trajectory_interpolated.txt", "--anchors", *a.anchors, "--out", o / "scene_scale.txt")
    s = rep["scene_scale"] = json.loads((o / "scene_scale.json").read_text())
    scaled(o / "b3/trajectory_registered.txt", o / "B3.txt", 1.0)
    scaled(o / "b3/trajectory_registered.txt", o / "B3_plain.txt", s["plain_factor"])
    scaled(o / "b3/trajectory_registered.txt", o / "B3_scene.txt", s["factor"])
    rep["status"] = "ok"
    (o / "final_report.json").write_text(json.dumps(rep, indent=2))
    print("factor", s["factor"], "from", s["source"], "| plain", s["plain_factor"], flush=True)


if __name__ == "__main__":
    main()
