#!/usr/bin/env python3
"""B0, B1 and B2: refine start poses with stereo points and fixed-rig bundle adjustment (docs/PREREG_VGGT.md, section 4).

B1 and B2 are the SAME function (stereo_first). Only the start trajectory differs: A2 for B1, C0 for B2.
Everything else is built here from the raw feature and matching database. No points, tracks or filters of the
classical reconstruction are used, and no ground truth.

    python vggt_bench/refine_from_poses.py --db database.db --rec data/seq01 --start A2.txt --method stereo_first --out runs/B1/seq01
"""
import argparse
import csv
import json
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pycolmap
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial.transform import Rotation as R

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as C  # noqa: E402

MAX_REPROJ_PX = 3.7       # the C0 mapper's limit: 0.01 in normalised coordinates
MIN_TRI_ANGLE_DEG = 1.0   # as in the C0 mapper
MAX_ROW_DIFF_PX = 2.0     # left and right images are rectified
MIN_DISPARITY_PX = 1.0
MIN_OBS_PER_FRAME = 15    # below this a frame counts as not registered
LOSS_SCALES_PX = (16.0, 4.0, 1.0)


def frame_index(name: str) -> int:
    return int(Path(name).stem)


def load_empty(db_path: Path):
    """Cameras, rig, frames, images and keypoints from the database. No poses, no points."""
    db = pycolmap.Database.open(db_path)
    rec = pycolmap.Reconstruction()
    rec.load(pycolmap.DatabaseCache.create(db, pycolmap.DatabaseCacheOptions()))
    db.close()
    return rec


def set_poses(rec, T_w_left):
    """The rig's reference sensor is the left camera. The right camera follows from the calibration."""
    frames = {}
    for im in rec.images.values():
        frames[im.frame_id] = frame_index(im.name)
    for fid, k in frames.items():
        m = np.linalg.inv(T_w_left[k])
        rec.frames[fid].rig_from_world = pycolmap.Rigid3d(m[:3, :4])
        if fid not in set(rec.reg_frame_ids()):
            rec.register_frame(fid)
    return frames


def left_poses(rec, n):
    T = np.full((n, 4, 4), np.nan)
    for im in rec.images.values():
        if im.name.startswith("left/") and im.has_pose:
            m = np.eye(4)
            m[:3] = np.asarray(im.cam_from_world().matrix())
            T[frame_index(im.name)] = np.linalg.inv(m)
    return T


def raw_tracks(db_path: Path):
    """Feature tracks from the verified matches alone. Tracks that visit one image twice are dropped."""
    c = sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True)
    ids = [i for i, in c.execute("select image_id from images order by image_id")]
    rows = dict(c.execute("select image_id, rows from keypoints"))
    count = np.array([rows.get(i, 0) for i in ids])
    start = dict(zip(ids, np.concatenate([[0], np.cumsum(count)[:-1]])))
    a, b = [], []
    for pid, r, blob in c.execute("select pair_id, rows, data from two_view_geometries where rows > 0"):
        j = pid % 2147483647
        i = (pid - j) // 2147483647
        m = np.frombuffer(blob, np.uint32).reshape(r, 2).astype(np.int64)
        a.append(start[i] + m[:, 0])
        b.append(start[j] + m[:, 1])
    c.close()
    a, b, n = np.concatenate(a), np.concatenate(b), int(count.sum())
    _, label = connected_components(coo_matrix((np.ones(len(a), np.int8), (a, b)), (n, n)), directed=False)
    image = np.repeat(np.array(ids, np.int64), count)
    point = np.concatenate([np.arange(k) for k in count])
    size = np.bincount(label)
    pairs = np.unique(np.stack([label, image], 1), axis=0)
    distinct = np.bincount(pairs[:, 0], minlength=len(size))
    keep = (size >= 3) & (distinct == size)
    info = {"tracks_3plus": int((size >= 3).sum()), "tracks_consistent": int(keep.sum()), "observations_consistent": int(size[keep].sum())}
    sel = np.flatnonzero(keep[label])
    order = sel[np.argsort(label[sel], kind="stable")]
    cuts = np.flatnonzero(np.diff(label[order])) + 1
    return [(image[g], point[g]) for g in np.split(order, cuts)], info


def stereo_points(rec, tracks, frames):
    """One 3D point per track: median over its left-right measurements, placed with the start poses."""
    cam = rec.cameras[next(i.camera_id for i in rec.images.values() if i.name.startswith("left/"))]
    f, _, cx, cy = np.array(cam.params)[:4]
    rig = next(iter(rec.rigs.values()))
    base = float(np.linalg.norm(np.asarray(next(iter(rig.non_ref_sensors.values())).translation)))
    info = {i: (im.name.startswith("left/"), im.frame_id) for i, im in rec.images.items()}
    uv = {i: np.array([p.xy for p in im.points2D]).reshape(-1, 2) for i, im in rec.images.items()}
    pose = {}
    for fid in frames:
        m = np.asarray(rec.frames[fid].rig_from_world.matrix())
        pose[fid] = (m[:, :3].T, -m[:, :3].T @ m[:, 3])
    used = 0
    for images, points in tracks:
        left, right = {}, {}
        for i, p in zip(images, points):
            is_left, fid = info[int(i)]
            (left if is_left else right)[fid] = uv[int(i)][p]
        world = []
        for fid in left.keys() & right.keys():
            (ul, vl), (ur, vr) = left[fid], right[fid]
            d = ul - ur
            if d < MIN_DISPARITY_PX or abs(vl - vr) > MAX_ROW_DIFF_PX:
                continue
            z = f * base / d
            rot, t = pose[fid]
            world.append(rot @ np.array([(ul - cx) * z / f, ((vl + vr) / 2 - cy) * z / f, z]) + t)
        if not world:
            continue
        tr = pycolmap.Track()
        for i, p in zip(images, points):
            tr.add_element(int(i), int(p))
        rec.add_point3D(np.median(world, axis=0), tr)
        used += 1
    return used


def bundle(rec, scale_px, iterations=100):
    """Rig and intrinsics fixed. One frame fixed, so the calibrated baseline alone sets the scale."""
    o = pycolmap.BundleAdjustmentOptions()
    o.refine_focal_length = o.refine_principal_point = o.refine_extra_params = o.refine_sensor_from_rig = False
    o.print_summary = False
    o.ceres.loss_function_type = pycolmap.LossFunctionType.CAUCHY
    o.ceres.loss_function_scale = scale_px
    o.ceres.solver_options.max_num_iterations = iterations
    o.ceres.solver_options.function_tolerance = 1e-6
    cfg = pycolmap.BundleAdjustmentConfig()
    for i in rec.reg_image_ids():
        cfg.add_image(i)
    cfg.set_constant_rig_from_world_pose(min(rec.reg_frame_ids()))
    s = pycolmap.create_default_bundle_adjuster(o, cfg, rec).solve()
    return str(s.termination_type).split(".")[-1]


def drop_outliers(rec):
    m = pycolmap.ObservationManager(rec)
    n = m.filter_observations_with_negative_depth()
    return int(n + m.filter_all_points3D(MAX_REPROJ_PX, MIN_TRI_ANGLE_DEG))


def retriangulate(rec, db_path):
    """All points again from the full match graph, with poses, rig and intrinsics held fixed."""
    o = pycolmap.IncrementalPipelineOptions()
    o.ba_refine_sensor_from_rig = o.ba_refine_focal_length = o.ba_refine_extra_params = o.ba_refine_principal_point = False
    o.mapper.filter_max_reproj_error = MAX_REPROJ_PX
    o.mapper.filter_min_tri_angle = MIN_TRI_ANGLE_DEG
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        return pycolmap.triangulate_points(rec, db_path, td, td, clear_points=True, options=o, refine_intrinsics=False)


def summary(rec):
    rec.update_point_3d_errors()
    per_frame, stereo, front, total = {}, 0, 0, 0
    is_left = {i: im.name.startswith("left/") for i, im in rec.images.items()}
    for im in rec.images.values():
        per_frame[im.frame_id] = per_frame.get(im.frame_id, 0) + im.num_points3D
    for p in rec.points3D.values():
        by_frame = {}
        for e in p.track.elements:
            by_frame.setdefault(rec.images[e.image_id].frame_id, set()).add(is_left[e.image_id])
        stereo += any(len(v) == 2 for v in by_frame.values())
    for im in list(rec.images.values())[::20]:
        m = np.asarray(im.cam_from_world().matrix())
        xyz = np.array([rec.points3D[q.point3D_id].xyz for q in im.points2D if q.has_point3D()]).reshape(-1, 3)
        front += int((xyz @ m[2, :3] + m[2, 3] > 0).sum())
        total += len(xyz)
    obs = np.array(list(per_frame.values()))
    return {"points": rec.num_points3D(), "points_seen_in_stereo": int(stereo), "observations": rec.compute_num_observations(),
            "mean_track_length": round(float(rec.compute_mean_track_length()), 2),
            "median_point_reproj_px": round(float(np.median([p.error for p in rec.points3D.values()])), 4), "share_in_front": round(front / max(total, 1), 4),
            "frames_below_50_observations": int((obs < 50).sum()), "min_observations_in_a_frame": int(obs.min())}


def finish(rec, db_path, log):
    """Shared by all methods: final BA, outlier removal, final BA."""
    log("final BA 1", termination=bundle(rec, LOSS_SCALES_PX[-1]))
    log("outliers removed", observations=drop_outliers(rec))
    log("final BA 2", termination=bundle(rec, LOSS_SCALES_PX[-1]))
    return rec


def stereo_first(rec, db_path, frames, log):
    """B1 and B2."""
    tracks, info = raw_tracks(db_path)
    log("tracks", **info)
    log("stereo points", placed=stereo_points(rec, tracks, frames))
    for s in LOSS_SCALES_PX:
        end = bundle(rec, s)
        behind = pycolmap.ObservationManager(rec).filter_observations_with_negative_depth()
        log(f"BA, Cauchy {s:g} px", termination=end, behind_camera_removed=int(behind))
    rec = retriangulate(rec, db_path)
    log("retriangulated")
    return finish(rec, db_path, log)


def fixed_pose(rec, db_path, frames, log):
    """B0."""
    rec = retriangulate(rec, db_path)
    log("triangulated")
    return finish(rec, db_path, log)


METHODS = {"stereo_first": stereo_first, "fixed_pose": fixed_pose}


def refine(db_path, T_start, method, verbose=True):
    """Returns left-camera poses [n,4,4] (NaN where not registered) and a log of every stage."""
    t0, stages = time.time(), []
    rec = load_empty(db_path)
    frames = set_poses(rec, T_start)

    def log(stage, **kw):
        stages.append({"stage": stage, "t_s": round(time.time() - t0, 1), **kw, **(summary(rec_now[0]) if rec_now[0].num_points3D() else {})})
        if verbose:
            print(stages[-1], flush=True)

    rec_now = [rec]
    original = globals()["retriangulate"]

    def tracked(r, d):
        rec_now[0] = original(r, d)
        return rec_now[0]

    globals()["retriangulate"] = tracked
    try:
        rec = METHODS[method](rec, db_path, frames, log)
    finally:
        globals()["retriangulate"] = original
    T = left_poses(rec, len(T_start))
    seen = np.zeros(len(T_start), int)
    for im in rec.images.values():
        seen[frame_index(im.name)] += im.num_points3D
    T[seen < MIN_OBS_PER_FRAME] = np.nan
    return T, stages


def write_outputs(out: Path, times, T):
    out.mkdir(parents=True, exist_ok=True)
    tf = np.array([float(t) for t in times])
    ok = ~np.isnan(T[:, 0, 0])
    idx = np.flatnonzero(ok)
    C.write_trajectory(out / "trajectory_registered.txt", [times[i] for i in idx], T[idx])
    filled = np.where(ok[:, None, None], T, C.interp_poses(tf[idx], T[idx], np.clip(tf, tf[idx[0]], tf[idx[-1]])))
    C.write_trajectory(out / "trajectory_interpolated.txt", times, filled)
    with (out / "registration_mask.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["timestamp_ms", "registered"])
        w.writerows([t, int(o)] for t, o in zip(times, ok))
    return int(ok.sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--rec", type=Path, required=True)
    ap.add_argument("--start", type=Path, required=True, help="start trajectory of the left camera")
    ap.add_argument("--method", choices=METHODS, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    _, times = C.load_timestamps(a.rec / "timestamps.csv")
    T0 = C.load_trajectory(a.start)[1]
    assert len(T0) == len(times), "the start trajectory must have one pose per frame"
    T, stages = refine(a.db, T0, a.method)
    n = write_outputs(a.out, times, T)
    (a.out / "report.json").write_text(json.dumps({"method": a.method, "start": str(a.start.name), "registered": n, "frames": len(times),
                                                   "pycolmap": pycolmap.__version__, "stages": stages}, indent=2))
    print(f"registered {n}/{len(times)}, wrote {a.out}")


if __name__ == "__main__":
    main()
