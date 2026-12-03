#!/usr/bin/env python3
"""Vision-only, fixed-stereo-rig SfM for one recording -> submission trajectory (left camera).

    pip install pycolmap opencv-python scipy numpy        # works natively on Windows, no COLMAP install
    python colmap_pipeline.py data/seq01 work/seq01 --out submit/seq01/trajectory.txt --calib calib.json

Steps (each timed, all logged to <work>/report.json):
  1. decode left/right by frame index, check counts vs timestamps.csv, write lossless PNG (or --jpg)
  2. SIFT features (pycolmap), one camera per folder (left/, right/)
  3. rig config: left = reference sensor, right = cam_from_rig from calibration; intrinsics from
     calibration (OPENCV model, native distortion - no undistort-resampling)
  4. sequential matching across frames (rig-aware), optional loop detection
  5. incremental mapping with rig extrinsics AND intrinsics held fixed (metric scale from baseline)
  6. export: cam_from_world is world->camera, so it is INVERTED to camera pose; quaternions written
     xyzw; one line per timestamp, verbatim timestamps; unregistered frames interpolated and FLAGGED;
     longest gap reported in frames and ms
Never trust the output before tests/test_scorer.py passes and a GT recording scores sensibly.
"""
import argparse
import json
import shutil
import time
from pathlib import Path

import cv2
import numpy as np
import pycolmap
from scipy.spatial.transform import Rotation as R

import common as C


class Timer:
    def __init__(self):
        self.t = {}

    def __call__(self, name):
        timer = self

        class _T:
            def __enter__(self):
                self.s = time.perf_counter()
                print(f"[{name}] ...", flush=True)

            def __exit__(self, *a):
                timer.t[name] = round(time.perf_counter() - self.s, 1)
                print(f"[{name}] {timer.t[name]} s", flush=True)
        return _T()


def decode(rec: Path, img_dir: Path, n_ts: int, ext: str, right_src=None):
    """Write left/NNNNNN.ext and right/NNNNNN.ext by frame index. If the right video ends early
    (e.g. a recovered truncated file), the remaining frames get a left image only."""
    for s in ("left", "right"):
        (img_dir / s).mkdir(parents=True, exist_ok=True)
    capL = cv2.VideoCapture(str(rec / "left.mp4"))
    capR = cv2.VideoCapture(str(right_src or rec / "right.mp4"))
    params = [cv2.IMWRITE_PNG_COMPRESSION, 1] if ext == "png" else [cv2.IMWRITE_JPEG_QUALITY, 97]
    k = nr = 0
    right_alive = capR.isOpened()
    while True:
        okL, fL = capL.read()
        if not okL:
            break
        okR, fR = capR.read() if right_alive else (False, None)
        if not okR:
            right_alive = False
        if k < n_ts:
            cv2.imwrite(str(img_dir / "left" / f"{k:06d}.{ext}"), cv2.cvtColor(fL, cv2.COLOR_BGR2GRAY), params)
            if okR:
                cv2.imwrite(str(img_dir / "right" / f"{k:06d}.{ext}"), cv2.cvtColor(fR, cv2.COLOR_BGR2GRAY), params)
                nr += 1
        k += 1
    note = None
    if k != n_ts or nr < min(k, n_ts):
        note = f"left frames {k}, right frames {nr}, timestamps {n_ts}; frames without right image are left-only"
        print("WARNING: " + note)
    return min(k, n_ts), note


def opencv_camera(intr: C.CamIntr, W, H, cam_id):
    d = list(intr.dist) + [0.0] * 5
    if abs(d[4]) > 0:
        model, params = "FULL_OPENCV", [intr.fx, intr.fy, intr.cx, intr.cy, d[0], d[1], d[2], d[3], d[4], 0, 0, 0]
    else:
        model, params = "OPENCV", [intr.fx, intr.fy, intr.cx, intr.cy, d[0], d[1], d[2], d[3]]
    if intr.model == "kb4":
        model, params = "OPENCV_FISHEYE", [intr.fx, intr.fy, intr.cx, intr.cy] + d[:4]
    return pycolmap.Camera(model=model, width=W, height=H, params=params, camera_id=cam_id)


def rigid3d(T):
    return pycolmap.Rigid3d(pycolmap.Rotation3d(R.from_matrix(T[:3, :3]).as_quat()), T[:3, 3])


def to44(rig3d):
    M = np.eye(4)
    M[:3, :] = np.asarray(rig3d.matrix())
    return M


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rec", type=Path)
    ap.add_argument("work", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--calib", type=Path)
    ap.add_argument("--jpg", action="store_true", help="JPEG q97 instead of lossless PNG (saves disk)")
    ap.add_argument("--overlap", type=int, default=10, help="sequential matching window (frames)")
    ap.add_argument("--loop", action="store_true", help="loop detection (needs vocab tree download)")
    ap.add_argument("--max-features", type=int, default=8192)
    ap.add_argument("--refine-intrinsics", action="store_true", help="let BA refine focal/pp/distortion")
    ap.add_argument("--refine-rig", action="store_true", help="let BA refine the stereo extrinsic")
    ap.add_argument("--threads", type=int, default=-1)
    ap.add_argument("--keep-images", action="store_true")
    ap.add_argument("--mapper", choices=["incremental", "global"], default="incremental",
                    help="global = GLOMAP inside pycolmap: much faster, compare on GT before trusting")
    ap.add_argument("--reuse-db", action="store_true", help="keep existing features+matches, redo mapping only")
    ap.add_argument("--skip-retri", action="store_true", help="global mapper: skip retriangulation (big speed-up)")
    ap.add_argument("--right-video", type=Path, help="override right video (e.g. recovered raw .h264)")
    a = ap.parse_args()

    tm = Timer()
    work = a.work
    img_dir, db_path, sparse = work / "images", work / "database.db", work / "sparse"
    reuse = a.reuse_db and db_path.exists()
    if work.exists() and not reuse:
        shutil.rmtree(work)
    if sparse.exists():
        shutil.rmtree(sparse)
    sparse.mkdir(parents=True)
    report = {"recording": str(a.rec)}

    tf, tf_raw = C.load_timestamps(a.rec / "timestamps.csv")
    cal = C.parse_calibration(a.calib or a.rec / "calibration.json")
    ext = "jpg" if a.jpg else "png"

    with tm("decode"):
        if reuse and (img_dir / "left").exists():
            n, note = len(list((img_dir / "left").iterdir())), "reused"
        else:
            n, note = decode(a.rec, img_dir, len(tf), ext, a.right_video)
        report["frames"] = n
        report["decode_note"] = note
    cap = cv2.VideoCapture(str(a.rec / "left.mp4"))
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if cal.width and (cal.width, cal.height) != (W, H):
        raise SystemExit(f"calibration is {cal.width}x{cal.height} but video is {W}x{H} - fix before running")

    if reuse:
        print("[features/rig/matching] reused from existing database")
    else:
      with tm("features"):
          eo = pycolmap.FeatureExtractionOptions()
          eo.sift.max_num_features = a.max_features
          eo.num_threads = a.threads
          pycolmap.extract_features(db_path, img_dir, camera_mode=pycolmap.CameraMode.PER_FOLDER, extraction_options=eo)

      with tm("rig"):
          camL = opencv_camera(cal.left, W, H, 1)
          camR = opencv_camera(cal.right, W, H, 2)
          right_from_left = C.inv(cal.T_left_right)  # COLMAP wants cam_from_rig = right_from_left
          cfg = pycolmap.RigConfig(cameras=[
              pycolmap.RigConfigCamera(ref_sensor=True, image_prefix="left/", camera=camL),
              pycolmap.RigConfigCamera(image_prefix="right/", camera=camR, cam_from_rig=rigid3d(right_from_left)),
          ])
          db = pycolmap.Database.open(db_path)
          pycolmap.apply_rig_config([cfg], db)
          report["db"] = {"images": db.num_images(), "frames": db.num_frames(), "rigs": db.num_rigs(),
                          "cameras": db.num_cameras()}
          db.close()
          print(f"  database: {report['db']}")
          if report["db"]["frames"] != n and not a.right_video:
              print("  !!! frames in DB != stereo pairs - rig grouping failed (check image prefixes)")

      with tm("matching"):
          po = pycolmap.SequentialPairingOptions()
          po.overlap = a.overlap
          po.quadratic_overlap = True
          po.loop_detection = a.loop
          mo = pycolmap.FeatureMatchingOptions()
          mo.num_threads = a.threads
          pycolmap.match_sequential(db_path, matching_options=mo, pairing_options=po)

    with tm("mapping"):
        if a.mapper == "incremental":
            opts = pycolmap.IncrementalPipelineOptions()
            opts.ba_refine_focal_length = a.refine_intrinsics
            opts.ba_refine_principal_point = a.refine_intrinsics
            opts.ba_refine_extra_params = a.refine_intrinsics
            opts.ba_refine_sensor_from_rig = a.refine_rig
            opts.multiple_models = True
            opts.num_threads = a.threads
            recs = pycolmap.incremental_mapping(db_path, img_dir, sparse, opts)
        else:
            go = pycolmap.GlobalPipelineOptions()
            go.num_threads = a.threads
            m = go.mapper
            m.refine_sensor_from_rig = a.refine_rig
            m.rotation_averaging.refine_sensor_from_rig = a.refine_rig
            m.global_positioning.refine_sensor_from_rig = a.refine_rig
            m.bundle_adjustment.refine_sensor_from_rig = a.refine_rig
            m.bundle_adjustment.refine_focal_length = a.refine_intrinsics
            m.bundle_adjustment.refine_principal_point = a.refine_intrinsics
            m.bundle_adjustment.refine_extra_params = a.refine_intrinsics
            m.skip_retriangulation = a.skip_retri
            recs = pycolmap.global_mapping(db_path, img_dir, sparse, go)
    report["mapper"] = a.mapper
    if not recs:
        raise SystemExit("mapping produced no model")
    sizes = {k: r.num_reg_images() for k, r in recs.items()}
    best = max(sizes, key=sizes.get)
    rec = recs[best]
    report["models"] = sizes
    if len(recs) > 1:
        print(f"  !!! {len(recs)} models {sizes} - using the largest; other segments are missing")

    # metric scale check: reconstructed baseline vs calibration baseline
    for rig in rec.rigs.values():
        for sid, s_from_rig in rig.non_ref_sensors.items():
            if s_from_rig is not None:
                b_rec = float(np.linalg.norm(np.asarray(s_from_rig.translation)))
                b_cal = float(np.linalg.norm(cal.T_left_right[:3, 3]))
                report["baseline_rec_mm"], report["baseline_cal_mm"] = b_rec * 1000, b_cal * 1000
                print(f"  baseline: reconstructed {b_rec*1000:.3f} mm vs calibration {b_cal*1000:.3f} mm")

    # export left-camera poses
    T = np.full((n, 4, 4), np.nan)
    for img in rec.images.values():
        if not img.name.startswith("left/") or not img.has_pose:
            continue
        k = int(Path(img.name).stem)
        if k < n:
            T[k] = C.inv(to44(img.cam_from_world()))     # world->cam  ->  cam pose in world
    reg = ~np.isnan(T[:, 0, 0])
    report["registered_frames"] = int(reg.sum())
    report["registered_pct"] = round(100 * reg.mean(), 2)
    gaps, k = [], 0
    while k < n:
        if not reg[k]:
            j = k
            while j < n and not reg[j]:
                j += 1
            gaps.append((k, j - 1, float(tf[min(j, n - 1)] - tf[max(k - 1, 0)])))
            k = j
        else:
            k += 1
    longest = max(gaps, key=lambda g: g[1] - g[0]) if gaps else None
    report["gaps"] = len(gaps)
    report["longest_gap"] = None if not longest else {"first": longest[0], "last": longest[1],
                                                        "frames": longest[1] - longest[0] + 1, "span_ms": round(longest[2], 1)}
    print(f"  registered {reg.sum()}/{n} left frames ({report['registered_pct']}%), {len(gaps)} gaps, longest {report['longest_gap']}")
    if reg.sum() < 2:
        raise SystemExit("too few registered frames")
    idx = np.flatnonzero(reg)
    filled = C.interp_poses(tf[idx], T[idx], np.clip(tf, tf[idx[0]], tf[idx[-1]]))
    out = np.where(reg[:, None, None], T, filled)
    out = C.inv(out[0]) @ out                                  # cosmetic: scorer aligns rigidly
    a.out.parent.mkdir(parents=True, exist_ok=True)
    C.write_trajectory(a.out, tf_raw[:n], out)
    (a.out.parent / "interpolated_frames.txt").write_text("".join(f"{tf_raw[k]}\n" for k in np.flatnonzero(~reg)))
    report["timing_s"] = tm.t
    report["total_s"] = round(sum(tm.t.values()), 1)
    (work / "report.json").write_text(json.dumps(report, indent=2))
    if not a.keep_images:
        shutil.rmtree(img_dir, ignore_errors=True)
    print(f"wrote {a.out}  ({n} poses, {report['total_s']} s total)")


if __name__ == "__main__":
    main()
