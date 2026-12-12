#!/usr/bin/env python3
"""C3, development: correct the pose of the right camera from the images. Uses no ground truth.

  estimate  bundle adjustment of one recording with the right camera's pose free. Focal lengths, principal points and
            distortion stay fixed. The result is rescaled so that the baseline keeps its calibrated length, so five
            numbers are estimated: three rotation angles and the direction of the baseline.
  apply     run the B2 backend with a given correction. The correction should come from OTHER recordings.

    python vggt_bench/calibrate_rig.py estimate --db seq01.db --start B2.txt --out c3/seq01.json
    python vggt_bench/calibrate_rig.py apply --db seq03.db --rec data/seq03 --start C0.txt --correction c3/seq01.json --out c3/seq03_from_seq01
"""
import argparse
import json
import shutil
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np
import pycolmap
from scipy.spatial.transform import Rotation as R

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import common as C  # noqa: E402
import refine_from_poses as B  # noqa: E402


def right_from_left(rec):
    rig = next(iter(rec.rigs.values()))
    m = np.asarray(next(iter(rig.non_ref_sensors.values())).matrix())
    return R.from_matrix(m[:, :3]), m[:, 3].copy()


def free_rig_bundle(rec, length):
    o = pycolmap.BundleAdjustmentOptions()
    o.refine_focal_length = o.refine_principal_point = o.refine_extra_params = False
    o.refine_sensor_from_rig = True
    o.print_summary = False
    o.ceres.loss_function_type = pycolmap.LossFunctionType.CAUCHY
    o.ceres.loss_function_scale = B.LOSS_SCALES_PX[-1]
    o.ceres.solver_options.max_num_iterations = 200
    o.ceres.solver_options.function_tolerance = 1e-7
    cfg = pycolmap.BundleAdjustmentConfig()
    for i in rec.reg_image_ids():
        cfg.add_image(i)
    cfg.set_constant_rig_from_world_pose(min(rec.reg_frame_ids()))
    end = str(pycolmap.create_default_bundle_adjuster(o, cfg, rec).solve().termination_type).split(".")[-1]
    # the size of the whole scene is free now: give the baseline its calibrated length back
    rec.transform(pycolmap.Sim3d(length / np.linalg.norm(right_from_left(rec)[1]), pycolmap.Rotation3d(), np.zeros(3)))
    return end


def correction(rec, rot0, t0):
    """Rotation added to the calibrated right camera, and the angle between new and calibrated baseline direction."""
    rot, t = right_from_left(rec)
    c0, c = -rot0.inv().apply(t0), -rot.inv().apply(t)  # right camera centre in the left camera frame
    return {"rotvec_deg": np.degrees((rot * rot0.inv()).as_rotvec()).tolist(), "baseline_direction": (c / np.linalg.norm(c)).tolist(),
            "baseline_tilt_y_z_deg": np.degrees((c / np.linalg.norm(c) - c0 / np.linalg.norm(c0))[1:]).tolist(), "baseline_mm": 1000 * float(np.linalg.norm(c))}


def estimate(a):
    t_start = time.time()
    T = C.load_trajectory(a.start)[1]
    rec = B.load_empty(a.db)
    B.set_poses(rec, T)
    rot0, t0 = right_from_left(rec)
    rec = B.retriangulate(rec, a.db)
    steps = []
    for _ in range(3):
        end = free_rig_bundle(rec, float(np.linalg.norm(t0)))
        steps.append({"termination": end, "dropped": B.drop_outliers(rec), **correction(rec, rot0, t0)})
        print({k: np.round(v, 5).tolist() if isinstance(v, list) else v for k, v in steps[-1].items()}, flush=True)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"database": a.db.name, "start": str(a.start), "runtime_s": round(time.time() - t_start, 1), "steps": steps, **correction(rec, rot0, t0)}, indent=2))
    times = [str(i) for i in range(len(T))]
    C.write_trajectory(a.out.with_suffix(".free_rig.txt"), times, B.left_poses(rec, len(T)))


def combine(files):
    """Plain mean of the corrections; they are far below one degree."""
    d = [json.loads(Path(f).read_text()) for f in files]
    u = np.mean([x["baseline_direction"] for x in d], 0)
    return np.mean([x["rotvec_deg"] for x in d], 0), u / np.linalg.norm(u)


def corrected_database(src, dst, rotvec_deg, direction):
    """Copy of the database with the corrected right camera."""
    shutil.copy(src, dst)
    rec = B.load_empty(dst)
    rot0, t0 = right_from_left(rec)
    rot = R.from_rotvec(np.radians(rotvec_deg)) * rot0
    t = -rot.apply(np.asarray(direction) * np.linalg.norm(t0))
    c = sqlite3.connect(dst)
    old = c.execute("select sensor_from_rig from rig_sensors").fetchall()
    assert len(old) == 1
    q, v = np.frombuffer(old[0][0], np.float64)[:4], np.frombuffer(old[0][0], np.float64)[4:]
    assert np.allclose(v, t0) and np.allclose(np.abs(q @ np.r_[rot0.as_quat()[3], rot0.as_quat()[:3]]), 1), "unexpected order in the database"
    x = rot.as_quat()
    c.execute("update rig_sensors set sensor_from_rig = ?", (np.r_[x[3], x[:3], t].astype(np.float64).tobytes(),))
    c.commit()
    c.close()
    rot1, t1 = right_from_left(B.load_empty(dst))
    assert (rot1.inv() * rot).magnitude() < 1e-9 and np.allclose(t1, t)


def apply(a):
    a.out.mkdir(parents=True, exist_ok=True)
    rotvec, direction = combine(a.correction)
    db = a.out / "database.db"
    corrected_database(a.db, db, rotvec, direction)
    _, times = C.load_timestamps(a.rec / "timestamps.csv")
    T, stages = B.refine(db, C.load_trajectory(a.start)[1], "stereo_first", verbose=False)
    n = B.write_outputs(a.out, times, T)
    (a.out / "report.json").write_text(json.dumps({"correction_from": [str(f) for f in a.correction], "rotvec_deg": rotvec.tolist(), "baseline_direction": direction.tolist(), "registered": n, "stages": stages}, indent=2))
    db.unlink()
    print(f"registered {n}/{len(times)}, wrote {a.out}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="what", required=True)
    e, p = sub.add_parser("estimate"), sub.add_parser("apply")
    for q in (e, p):
        for k in ("db", "start", "out"):
            q.add_argument(f"--{k}", type=Path, required=True)
    p.add_argument("--rec", type=Path, required=True)
    p.add_argument("--correction", type=Path, nargs="+", required=True)
    a = ap.parse_args()
    {"estimate": estimate, "apply": apply}[a.what](a)


if __name__ == "__main__":
    main()
