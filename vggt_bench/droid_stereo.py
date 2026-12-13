#!/usr/bin/env python3
"""Stereo DROID-SLAM on one recording, with the settings of its EuRoC script. Exports raw metric poses, never opens a reference.

    python vggt_bench/droid_stereo.py --droid DROID-SLAM --weights droid.pth --rec rec/Left1Dil --out runs/droid/Left1Dil_1

DROID-SLAM assumes a stereo baseline of 0.10 m (src/droid_kernels.cu, geom/projective_ops.py). Positions are therefore
multiplied once by the calibrated baseline / 0.10. No other scale is applied.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import common as C  # noqa: E402

HEIGHT, WIDTH, DROID_BASELINE_M = 320, 512, 0.10
EUROC = dict(buffer=512, image_size=[HEIGHT, WIDTH], disable_vis=True, stereo=True, beta=0.3, filter_thresh=2.4, warmup=15, keyframe_thresh=3.0,
             frontend_thresh=17.5, frontend_window=20, frontend_radius=2, frontend_nms=1, backend_thresh=24.0, backend_radius=2, backend_nms=2,
             upsample=False, asynchronous=False, frontend_device="cuda", backend_device="cuda")


def scaled_intrinsics(left):
    """As in test_euroc.py: focal length and principal point times the resize factor, without a half-pixel shift."""
    sx, sy = WIDTH / left["width"], HEIGHT / left["height"]
    return [left["fx"] * sx, left["fy"] * sy, left["cx"] * sx, left["cy"] * sy]


def to_poses(raw, baseline_m):
    """Droid.terminate returns world_from_camera rows tx ty tz qx qy qz qw in units of baseline / 0.10."""
    raw = np.asarray(raw, float)
    return C.poses_from_tq(raw[:, :3] * (baseline_m / DROID_BASELINE_M), raw[:, 3:])


def read_video(path):
    cap, out = cv2.VideoCapture(str(path)), []
    while True:
        ok, im = cap.read()
        if not ok:
            return out
        out.append(cv2.resize(im, (WIDTH, HEIGHT)))


def main():
    ap = argparse.ArgumentParser()
    for k in ("droid", "weights", "rec", "out"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    ap.add_argument("--stride", type=int, default=2, help="track every n-th frame, the others are filled in (EuRoC script: 2)")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    import torch
    sys.path.insert(0, str(a.droid / "droid_slam"))
    from droid import Droid

    cal = json.loads((a.rec / "calibration.json").read_text())
    _, times = C.load_timestamps(a.rec / "timestamps.csv")
    t0 = time.perf_counter()
    left, right = read_video(a.rec / "left.mp4"), read_video(a.rec / "right.mp4")
    assert len(left) == len(right) == len(times), (len(left), len(right), len(times))
    K = torch.tensor(scaled_intrinsics(cal["left"]), dtype=torch.float32)
    stream = [(k, torch.from_numpy(np.stack(p)).permute(0, 3, 1, 2).float(), K.clone()) for k, p in enumerate(zip(left, right))]
    t1 = time.perf_counter()
    torch.cuda.reset_peak_memory_stats()
    droid = Droid(SimpleNamespace(weights=str(a.weights), **EUROC))
    for k, images, intr in stream[::a.stride]:
        droid.track(k, images, intrinsics=intr)
    raw = droid.terminate(stream)
    keyframes = int(droid.video.counter.value)
    t2 = time.perf_counter()
    assert raw.shape == (len(times), 7), raw.shape
    np.save(a.out / "raw.npy", raw)
    finite = np.isfinite(raw).all(1)
    T = to_poses(raw[finite], cal["baseline_m"])
    C.write_trajectory(a.out / "trajectory.txt", [x for x, f in zip(times, finite) if f], T)
    commit = lambda d: subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    rep = dict(recording=a.rec.name, frames=len(times), poses=int(finite.sum()), keyframes=keyframes, stride=a.stride, baseline_m=cal["baseline_m"], scale_conversion=cal["baseline_m"] / DROID_BASELINE_M,
               droid_commit=commit(a.droid), commit=commit(ROOT), weights_sha256=hashlib.sha256(a.weights.read_bytes()).hexdigest(), settings=EUROC, load_s=round(t1 - t0, 1), run_s=round(t2 - t1, 1),
               peak_gpu_gb=round(torch.cuda.max_memory_allocated() / 1e9, 2), gpu=torch.cuda.get_device_name(0), torch=torch.__version__)
    (a.out / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: v for k, v in rep.items() if k != "settings"}))


if __name__ == "__main__":
    main()
