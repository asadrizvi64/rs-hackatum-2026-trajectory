#!/usr/bin/env python3
"""Run VGGT once per window on one recording and cache the raw camera predictions (docs/PREREG_VGGT.md, section 4).

A0, A1 and A2 all read this cache (vggt_align.py), so they differ only in the alignment.
Reads left.mp4, right.mp4 and timestamps.csv. Ground truth is not read and need not be present.

    python vggt_bench/vggt_infer.py --rec data/seq01 --out results/seq01_w128.npz --window 128
"""
import argparse
import hashlib
import json
import subprocess
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np
import torch

MEMORY_LIMIT = 0.90


def window_starts(n: int, w: int) -> list[int]:
    """Stride w/2; one extra window over the final w frames if the last full window ends early."""
    if n < w:
        raise ValueError(f"{n} frames are fewer than one window of {w}")
    starts = list(range(0, n - w + 1, w // 2))
    if starts[-1] + w < n:
        starts.append(n - w)
    return starts


def decode(video: Path, dst: Path, side: str) -> list[str]:
    cap, paths = cv2.VideoCapture(str(video)), []
    while True:
        ok, frame = cap.read()
        if not ok:
            return paths
        p = dst / f"{side}_{len(paths):05d}.png"
        cv2.imwrite(str(p), frame, [cv2.IMWRITE_PNG_COMPRESSION, 1])
        paths.append(str(p))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rec", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--window", type=int, default=128, help="stereo pairs per window")
    ap.add_argument("--passes", type=int, default=1, help="2 = run everything twice to measure repeatability")
    ap.add_argument("--model", default="facebook/VGGT-1B")
    a = ap.parse_args()

    from vggt.models.vggt import VGGT
    from vggt.utils.load_fn import load_and_preprocess_images
    from vggt.utils.pose_enc import pose_encoding_to_extri_intri

    assert torch.cuda.is_available(), "run on a GPU node"
    total_gb = torch.cuda.get_device_properties(0).total_memory / 2**30
    n_ts = sum(1 for line in (a.rec / "timestamps.csv").read_text().splitlines() if line.strip() and line.strip()[0].isdigit())

    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory() as td:
        left, right = (decode(a.rec / f"{s}.mp4", Path(td), s) for s in ("left", "right"))
        if not len(left) == len(right) == n_ts:
            raise SystemExit(f"frame counts differ: left {len(left)}, right {len(right)}, timestamps {n_ts}")
        n = len(left)
        # order: L0, R0, L1, R1, ... so the first image, VGGT's reference view, is a left image
        images = load_and_preprocess_images([p for pair in zip(left, right) for p in pair])
    t_load = time.perf_counter() - t0
    print(f"{a.rec.name}: {n} stereo pairs, input {tuple(images.shape)}, decoded in {t_load:.0f} s", flush=True)

    model = VGGT.from_pretrained(a.model).to("cuda").eval()
    starts = window_starts(n, a.window)
    enc, ext, intr, runtime, peak = [], [], [], [], []
    for p in range(a.passes):
        for s in starts:
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats()
            x = images[2 * s:2 * (s + a.window)].to("cuda")[None]
            torch.cuda.synchronize()
            t = time.perf_counter()
            with torch.no_grad(), torch.autocast(device_type="cuda", dtype=torch.bfloat16):
                pose_enc = model(x)["pose_enc"]
            torch.cuda.synchronize()
            runtime.append(time.perf_counter() - t)
            peak.append(torch.cuda.max_memory_allocated() / 2**30)
            e, k = pose_encoding_to_extri_intri(pose_enc.float(), x.shape[-2:])
            enc.append(pose_enc.float().cpu().numpy()[0])
            ext.append(e.double().cpu().numpy()[0])
            intr.append(k.double().cpu().numpy()[0])
            print(f"pass {p} window {s}-{s + a.window - 1}: {runtime[-1]:.1f} s, peak {peak[-1]:.2f} of {total_gb:.2f} GB", flush=True)
            if peak[-1] > MEMORY_LIMIT * total_gb:
                raise SystemExit(f"STOP: peak memory {peak[-1]:.2f} GB is above {MEMORY_LIMIT:.0%} of {total_gb:.2f} GB")

    shape = (a.passes, len(starts), 2 * a.window)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    meta = {
        "recording": a.rec.name, "frames": n, "window": a.window, "stride": a.window // 2, "passes": a.passes,
        "image_order": "L0,R0,L1,R1,...", "input_shape": list(images.shape[1:]), "dtype": "bfloat16",
        "gpu": torch.cuda.get_device_name(0), "gpu_total_gb": round(total_gb, 2), "peak_gpu_gb": round(max(peak), 2),
        "inference_s_per_pass": round(sum(runtime) / a.passes, 1), "load_s": round(t_load, 1),
        "torch": torch.__version__, "model": str(a.model), "commit": commit,
        "video_sha256": {s: hashlib.sha256((a.rec / f"{s}.mp4").read_bytes()).hexdigest() for s in ("left", "right")},
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out, starts=np.array(starts), pose_enc=np.array(enc).reshape(*shape, -1),
                        extrinsics_w2c=np.array(ext).reshape(*shape, 3, 4), intrinsics=np.array(intr).reshape(*shape, 3, 3),
                        runtime_s=np.array(runtime).reshape(shape[:2]), peak_gb=np.array(peak).reshape(shape[:2]),
                        meta=json.dumps(meta))
    print("INFER_OK", json.dumps(meta), flush=True)


if __name__ == "__main__":
    main()
