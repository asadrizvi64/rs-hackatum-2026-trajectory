#!/usr/bin/env python3
"""Run VGGT-Omega once per window on one recording and cache the raw camera predictions.

Mirrors vggt_bench/vggt_infer.py (VGGT-1B): window_starts() and decode() are verbatim copies, the image order and the
npz keys are the same, so vggt_align.py reads the file unchanged. Ground truth is not read.

Differences, all from the official VGGT-Omega code (commit 48b23c8): preprocessing load_and_preprocess_images(
mode="balanced", image_resolution=512, patch 16), strict state-dict loading, decoding with encoding_to_camera(),
and no outer autocast because the model sets bfloat16 for the aggregator and float32 for the heads itself.

    python omega_infer.py --rec data/seq01 --ckpt weights/vggt_omega_1b_512.pt --out results/seq01_w128.npz --passes 2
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
OFFICIAL = {  # file name: (bytes on huggingface.co/facebook/VGGT-Omega at 1041e80, resolution the authors state)
    "vggt_omega_1b_512.pt": (4576706117, 512),
    "vggt_omega_1b_416_reproduce.pt": (4576703488, 416),
}
RANDOM = "RANDOM_WEIGHTS"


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


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1 << 24):
            h.update(block)
    return h.hexdigest()


def check_name(ckpt: Path, out: Path, resolution: int, random_weights: bool):
    """Real and random weights can never be confused: the file names must say which one it is."""
    if random_weights:
        if RANDOM not in ckpt.name or RANDOM not in out.name:
            raise SystemExit(f"--random-weights needs {RANDOM} in both the checkpoint and the output file name")
        return
    if RANDOM in ckpt.name or RANDOM in out.name or ckpt.name not in OFFICIAL:
        raise SystemExit(f"{ckpt.name} is not one of the official files {sorted(OFFICIAL)}")
    size, res = OFFICIAL[ckpt.name]
    if ckpt.stat().st_size != size:
        raise SystemExit(f"{ckpt.name} has {ckpt.stat().st_size} bytes, the official file has {size}")
    if resolution != res:
        raise SystemExit(f"{ckpt.name} is meant for --resolution {res}, not {resolution}")


def save(out: Path, starts, enc, ext, intr, runtime, peak, meta, reserved=None):
    """The keys and shapes of vggt_infer.py: [pass, window, 2W, ...]."""
    shape = np.shape(enc)[:3]
    extra = {} if reserved is None else {"reserved_gb": np.array(reserved).reshape(shape[:2])}
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, starts=np.array(starts), pose_enc=np.array(enc), extrinsics_w2c=np.array(ext),
                        intrinsics=np.array(intr), runtime_s=np.array(runtime).reshape(shape[:2]),
                        peak_gb=np.array(peak).reshape(shape[:2]), meta=json.dumps(meta), **extra)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rec", type=Path, required=True)
    ap.add_argument("--ckpt", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--window", type=int, default=128, help="stereo pairs per window")
    ap.add_argument("--passes", type=int, default=1, help="2 = run everything twice to measure repeatability")
    ap.add_argument("--resolution", type=int, default=512)
    ap.add_argument("--expected-sha256", default="", help="stop if the checkpoint differs")
    ap.add_argument("--max-windows", type=int, default=0, help="test only: the first N windows")
    ap.add_argument("--random-weights", action="store_true", help="test only: the checkpoint holds random numbers")
    a = ap.parse_args()
    check_name(a.ckpt, a.out, a.resolution, a.random_weights)
    if a.max_windows and not a.random_weights:
        raise SystemExit("--max-windows is for the random-weight test only")

    import vggt_omega
    from vggt_omega.models import VGGTOmega
    from vggt_omega.utils.load_fn import load_and_preprocess_images
    from vggt_omega.utils.pose_enc import encoding_to_camera

    repo = Path(vggt_omega.__file__).resolve().parents[1]
    git = lambda *c: subprocess.run(["git", "-C", str(repo), *c], capture_output=True, text=True, check=True).stdout.strip()
    omega_commit, changed = git("rev-parse", "HEAD"), git("diff", "HEAD", "--name-only")
    if changed:
        raise SystemExit(f"the official code was changed: {changed}")

    assert torch.cuda.is_available() and torch.cuda.is_bf16_supported(), "run on a GPU node"
    total_gb = torch.cuda.get_device_properties(0).total_memory / 2**30
    digest = sha256(a.ckpt)
    print(f"checkpoint {a.ckpt.name} {a.ckpt.stat().st_size} bytes sha256 {digest}", flush=True)
    if a.expected_sha256 and digest != a.expected_sha256.lower():
        raise SystemExit(f"STOP: expected sha256 {a.expected_sha256}")
    n_ts = sum(1 for line in (a.rec / "timestamps.csv").read_text().splitlines() if line.strip() and line.strip()[0].isdigit())

    # strict loading first, so a wrong file fails before the slow decoding
    t0 = time.perf_counter()
    state = torch.load(a.ckpt, map_location="cpu", weights_only=True)
    state = state.get("model", state.get("state_dict", state))  # as in the official eval/model.py
    model = VGGTOmega()
    model.load_state_dict(state, strict=True)
    n_tensors, n_params = len(state), sum(p.numel() for p in model.parameters())
    del state
    model = model.to("cuda").eval()
    print(f"strict load OK: {n_tensors} tensors, {n_params} parameters, {time.perf_counter() - t0:.0f} s, "
          f"{torch.cuda.memory_allocated() / 2**30:.2f} GB on the GPU", flush=True)

    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory() as td:
        left, right = (decode(a.rec / f"{s}.mp4", Path(td), s) for s in ("left", "right"))
        if not len(left) == len(right) == n_ts:
            raise SystemExit(f"frame counts differ: left {len(left)}, right {len(right)}, timestamps {n_ts}")
        n = len(left)
        starts = window_starts(n, a.window)
        if a.max_windows:
            starts = starts[:a.max_windows]
        # order: L0, R0, L1, R1, ... so the first image, the reference view, is a left image
        images = load_and_preprocess_images([p for pair in zip(left, right) for p in pair][:2 * (starts[-1] + a.window)],
                                            mode="balanced", image_resolution=a.resolution, patch_size=16)
    t_load = time.perf_counter() - t0
    print(f"{a.rec.name}: {n} stereo pairs, input {tuple(images.shape)}, range {images.min():.3f}..{images.max():.3f}, "
          f"decoded in {t_load:.0f} s, windows {starts}", flush=True)

    seen = {}
    model.aggregator.register_forward_hook(lambda m, i, o: seen.update(tokens=str(o[0][-1].dtype), shape=tuple(o[0][-1].shape)))
    for name, block in (("frame attention", model.aggregator.frame_blocks[-1]), ("global attention", model.aggregator.inter_frame_blocks[-1]),
                        ("camera head attention", model.camera_head.trunk[-1])):
        block.attn.qkv.register_forward_hook(lambda m, i, o, name=name: seen.update({name: str(o.dtype)}))
    enc, ext, intr, runtime, peak, reserved = [], [], [], [], [], []
    for p in range(a.passes):
        for s in starts:
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats()
            x = images[2 * s:2 * (s + a.window)].to("cuda")[None]
            torch.cuda.synchronize()
            t = time.perf_counter()
            with torch.inference_mode():
                pose_enc = model(x)["pose_enc"]
            torch.cuda.synchronize()
            runtime.append(time.perf_counter() - t)
            peak.append(torch.cuda.max_memory_allocated() / 2**30)
            reserved.append(torch.cuda.max_memory_reserved() / 2**30)
            seen.update(pose_enc=str(pose_enc.dtype))
            if not torch.isfinite(pose_enc).all():
                raise SystemExit(f"STOP: window {s} has values that are not finite")
            e, k = encoding_to_camera(pose_enc.float(), x.shape[-2:])
            enc.append(pose_enc.float().cpu().numpy()[0])
            ext.append(e.double().cpu().numpy()[0])
            intr.append(k.double().cpu().numpy()[0])
            print(f"pass {p} window {s}-{s + a.window - 1}: {runtime[-1]:.1f} s, peak {peak[-1]:.2f} "
                  f"(reserved {reserved[-1]:.2f}) of {total_gb:.2f} GB", flush=True)
            if peak[-1] > MEMORY_LIMIT * total_gb:
                raise SystemExit(f"STOP: peak memory {peak[-1]:.2f} GB is above {MEMORY_LIMIT:.0%} of {total_gb:.2f} GB")

    shape = (a.passes, len(starts), 2 * a.window)
    meta = {
        "recording": a.rec.name, "frames": n, "window": a.window, "stride": a.window // 2, "passes": a.passes,
        "image_order": "L0,R0,L1,R1,...", "input_shape": list(images.shape[1:]),
        "dtype": {k: v.replace("torch.", "") for k, v in seen.items() if k != "shape"}, "tokens_shape": list(seen["shape"]),
        "gpu": torch.cuda.get_device_name(0), "gpu_total_gb": round(total_gb, 2), "peak_gpu_gb": round(max(peak), 2),
        "peak_reserved_gb": round(max(reserved), 2), "inference_s_per_pass": round(sum(runtime) / a.passes, 1),
        "load_s": round(t_load, 1), "torch": torch.__version__,
        "model": f"{RANDOM}, NOT A RESULT" if a.random_weights else "facebook/VGGT-Omega", "random_weights": a.random_weights,
        "checkpoint": a.ckpt.name, "checkpoint_bytes": a.ckpt.stat().st_size, "checkpoint_sha256": digest,
        "state_dict": {"strict": True, "tensors": n_tensors, "parameters": n_params},
        "preprocessing": f"official load_and_preprocess_images, balanced, {a.resolution}, patch 16",
        "commit": omega_commit, "script_sha256": sha256(Path(__file__)),
        "video_sha256": {s: hashlib.sha256((a.rec / f"{s}.mp4").read_bytes()).hexdigest() for s in ("left", "right")},
    }
    save(a.out, starts, np.array(enc).reshape(*shape, -1), np.array(ext).reshape(*shape, 3, 4),
         np.array(intr).reshape(*shape, 3, 3), runtime, peak, meta, reserved)
    print("INFER_OK", json.dumps(meta), flush=True)


if __name__ == "__main__":
    main()
