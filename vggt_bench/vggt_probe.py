#!/usr/bin/env python3
"""Probe the VGGT API on RANDOM images at the real resolution. No recording is read.

Answers, before any ground-truth run (see docs/PREREG_VGGT.md section 8):
  * which output keys `model(images)` returns
  * the pose_enc -> extrinsic/intrinsic shapes and convention
  * whether the first extrinsic is the identity (i.e. the reference frame is the first input frame)
  * the preprocessed image shape for a 960x600 frame

Usage (on an Alpha GPU node, inside the job environment):
    python vggt_bench/vggt_probe.py --out results/vggt_probe.json
"""
import argparse
import json
import platform
import sys
import tempfile
from pathlib import Path

import numpy as np
import torch
from PIL import Image


def make_random_pngs(dst: Path, n: int, w: int = 960, h: int = 600, seed: int = 0):
    """Random RGB frames at the recording resolution. Content is noise by design."""
    rng = np.random.default_rng(seed)
    paths = []
    for i in range(n):
        arr = rng.integers(0, 256, size=(h, w, 3), dtype=np.uint8)
        p = dst / f"rand_{i:03d}.png"
        Image.fromarray(arr).save(p)
        paths.append(str(p))
    return paths


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=2, help="number of random frames to feed")
    ap.add_argument("--model", default="facebook/VGGT-1B")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    from vggt.models.vggt import VGGT
    from vggt.utils.load_fn import load_and_preprocess_images
    from vggt.utils.pose_enc import pose_encoding_to_extri_intri

    assert torch.cuda.is_available(), "run on a GPU node"
    dev = "cuda"
    cap = torch.cuda.get_device_capability()[0]
    dtype = torch.bfloat16 if cap >= 8 else torch.float16

    info = {
        "python": sys.version.split()[0],
        "torch": torch.__version__,
        "cuda_runtime": torch.version.cuda,
        "gpu": torch.cuda.get_device_name(0),
        "gpu_total_gb": round(torch.cuda.get_device_properties(0).total_memory / 2**30, 2),
        "platform": platform.platform(),
        "dtype": str(dtype),
        "frames": a.frames,
    }

    with tempfile.TemporaryDirectory() as td:
        paths = make_random_pngs(Path(td), a.frames)
        images = load_and_preprocess_images(paths).to(dev)
    info["preprocessed_shape"] = list(images.shape)
    info["preprocessed_range"] = [float(images.min()), float(images.max())]

    model = VGGT.from_pretrained(a.model).to(dev).eval()
    with torch.no_grad(), torch.autocast(device_type="cuda", dtype=dtype):
        out = model(images)

    info["output_keys"] = sorted(out.keys()) if isinstance(out, dict) else ["<not a dict>"]
    info["output_types"] = {k: type(v).__name__ for k, v in out.items()} if isinstance(out, dict) else {}
    shapes = {}
    for k, v in out.items() if isinstance(out, dict) else []:
        if torch.is_tensor(v):
            shapes[k] = list(v.shape)
    info["output_shapes"] = shapes

    if "pose_enc" in out:
        pose_enc = out["pose_enc"]
        extr, intr = pose_encoding_to_extri_intri(pose_enc, images.shape[-2:])
        extr = extr.float().cpu().numpy()
        intr = intr.float().cpu().numpy()
        info["extrinsic_shape"] = list(extr.shape)
        info["intrinsic_shape"] = list(intr.shape)
        # Batch dimension is 1; take the first sequence.
        e0 = extr[0, 0] if extr.ndim == 4 else extr[0]
        R0 = e0[:3, :3]
        t0 = e0[:3, 3]
        info["first_extrinsic_R_is_identity"] = bool(np.allclose(R0, np.eye(3), atol=1e-4))
        info["first_extrinsic_t_norm"] = float(np.linalg.norm(t0))
        if a.frames >= 2:
            e1 = extr[0, 1] if extr.ndim == 4 else extr[1]
            info["baseline_frame0_to_frame1_units"] = float(np.linalg.norm(e1[:3, 3] - t0))
    else:
        info["pose_enc_missing"] = True
        info["note"] = "no 'pose_enc' key; inspect output_keys and check the README before the freeze"

    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(info, indent=2))
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
