#!/usr/bin/env python3
"""Repeat the C0 mapping from ONE feature and matching database with different seeds (docs/PREREG_VGGT.md, section 5).

colmap_pipeline.py is used unchanged. Its global mapper has no seed option, so the seed is set here.
Every run gets a new folder and a copy of the database; the source database is only read.

    python vggt_bench/run_c0_repeats.py --rec data/seq03 --db work/seq03/database.db --out runs/seq03 --seeds 1 2 3 4 5
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
FLAGS = ["--max-features", "4096", "--overlap", "8", "--mapper", "global", "--skip-retri", "--reuse-db"]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def one_run(rec: Path, work: Path, seed: int):
    """Runs in a child process: seed pycolmap, then call the unchanged pipeline."""
    import pycolmap
    import colmap_pipeline
    pycolmap.set_random_seed(seed)
    original = pycolmap.GlobalPipelineOptions

    def seeded():
        o = original()
        o.random_seed = seed
        return o

    pycolmap.GlobalPipelineOptions = seeded
    sys.argv = ["colmap_pipeline.py", str(rec), str(work), "--out", str(work / "v1.txt"), *FLAGS]
    colmap_pipeline.main()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rec", type=Path, required=True)
    ap.add_argument("--db", type=Path, help="source database with features and matches")
    ap.add_argument("--out", type=Path, help="parent folder for the run folders")
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3, 4, 5])
    ap.add_argument("--child", type=int, help=argparse.SUPPRESS)
    ap.add_argument("--work", type=Path, help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.child is not None:
        return one_run(a.rec, a.work, a.child)

    import cv2
    import numpy
    import pycolmap
    import scipy
    from ref_scorer import score

    commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    db_hash = sha256(a.db)
    config = {
        "recording": a.rec.name, "flags": FLAGS, "seed_set_by": "run_c0_repeats.py", "db_sha256": db_hash, "commit": commit,
        "pipeline_sha256": sha256(ROOT / "colmap_pipeline.py"), "python": platform.python_version(),
        "pycolmap": pycolmap.__version__, "opencv": cv2.__version__, "numpy": numpy.__version__, "scipy": scipy.__version__,
        "os": platform.platform(), "cpu": platform.processor(), "logical_cpus": os.cpu_count(), "threads": "all (-1)",
    }
    config_hash = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "config.json").write_text(json.dumps({**config, "config_sha256": config_hash}, indent=2))
    table = a.out / "repeats.csv"
    print("config", config_hash[:12], "db", db_hash[:12], flush=True)

    for seed in a.seeds:
        work = a.out / f"global_seed_{seed:03d}"
        if work.exists():
            raise SystemExit(f"{work} exists already; run folders are never reused")
        work.mkdir()
        shutil.copy2(a.db, work / "database.db")
        row = {"date": dt.datetime.now().isoformat(timespec="seconds"), "recording": a.rec.name, "seed": seed,
               "config": config_hash[:12], "status": "ok"}
        t0 = time.time()
        with (work.parent / f"global_seed_{seed:03d}.log").open("w") as log:
            code = subprocess.run([sys.executable, __file__, "--rec", str(a.rec), "--work", str(work), "--child", str(seed)],
                                  stdout=log, stderr=subprocess.STDOUT).returncode
        row["runtime_s"] = round(time.time() - t0, 1)
        try:
            if code:
                raise RuntimeError(f"pipeline exit code {code}")
            est, gt = work / "v1.txt", a.rec / "trajectory.txt"
            subprocess.run([sys.executable, str(ROOT / "evaluate.py"), "--gt", str(gt), "--est", str(est), "--json",
                            str(work / "score.json")], check=True, capture_output=True, text=True)
            ev = next(iter(json.loads((work / "score.json").read_text()).values()))
            ref, rep = score(gt, est), json.loads((work / "report.json").read_text())
            row.update(pos_rmse_mm=round(1000 * ev["ate_se3"]["rmse_m"], 4), sim3_rmse_mm=round(1000 * ev["ate_sim3"]["rmse_m"], 4),
                       sim3_scale=round(ev["sim3_scale"], 5), rot_rmse_deg=round(ev["ate_se3"]["rot_rmse_deg"], 4),
                       p95_mm=round(float(ref["pos_p95_mm"]), 4), registered_pct=rep["registered_pct"],
                       db_frames=rep["frames"], mapping_s=rep["timing_s"]["mapping"],
                       scorer_diff_mm=f"{abs(ref['pos_rmse_mm'] - 1000 * ev['ate_se3']['rmse_m']):.1e}")
        except Exception as e:
            row.update(status="error", note=f"{type(e).__name__}: {e}"[:200])
            traceback.print_exc()
        (work / "database.db").unlink(missing_ok=True)  # identical to the source, whose hash is in config.json
        fields = ["date", "recording", "seed", "config", "status", "pos_rmse_mm", "sim3_rmse_mm", "sim3_scale", "rot_rmse_deg",
                  "p95_mm", "registered_pct", "db_frames", "runtime_s", "mapping_s", "scorer_diff_mm", "note"]
        new = not table.exists()
        with table.open("a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
            if new:
                w.writeheader()
            w.writerow(row)
        print(row, flush=True)


if __name__ == "__main__":
    main()
