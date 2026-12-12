#!/usr/bin/env python3
"""Peak GPU memory of one VGGT forward pass, on RANDOM tensors at the real preprocessed shape.

No recording is read. Memory depends on the number and size of the images, not their content
(docs/PREREG_VGGT.md section 3). Every attempt is appended to results/vggt_runs.csv, failures included.

Window size W counts stereo pairs, so W pairs = 2W images per call. Default images: 32, 64, 128, 256.

Usage (one GPU, inside the job environment):
    python vggt_bench/memory_test.py --images 32 64 128 256 --runs-csv results/vggt_runs.csv --tag mem-v1
"""
import argparse
import csv
import datetime as dt
import subprocess
import sys
import time
from pathlib import Path

import torch

H, W = 322, 518  # 960x600 frame after load_and_preprocess_images(mode="crop"), see vggt_probe.py
RUN_FIELDS = [
    "run_id", "date", "tag", "method", "seq", "window_images", "status",
    "peak_gpu_gb", "runtime_s", "gpu", "notes", "commit",
]


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def append_run(csv_path: Path, row: dict):
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    new = not csv_path.exists() or csv_path.stat().st_size == 0
    with csv_path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=RUN_FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)


def next_run_id(csv_path: Path) -> int:
    if not csv_path.exists():
        return 1
    with csv_path.open() as f:
        return max(1, sum(1 for _ in f))  # header counts as one, so the next id is the row count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", type=int, nargs="+", default=[32, 64, 128, 256])
    ap.add_argument("--model", default="facebook/VGGT-1B")
    ap.add_argument("--tag", default="mem")
    ap.add_argument("--runs-csv", type=Path, default=Path("results/vggt_runs.csv"))
    a = ap.parse_args()

    from vggt.models.vggt import VGGT

    assert torch.cuda.is_available(), "run on a GPU node"
    gpu = torch.cuda.get_device_name(0)
    cap = torch.cuda.get_device_capability()[0]
    dtype = torch.bfloat16 if cap >= 8 else torch.float16
    device_gb = torch.cuda.get_device_properties(0).total_memory / 2**30

    model = VGGT.from_pretrained(a.model).to("cuda").eval()
    commit = git_commit()
    print(f"gpu={gpu} capacity_gb={device_gb:.1f} dtype={dtype} commit={commit}", flush=True)

    for n in a.images:
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
        x = torch.rand(1, n, 3, H, W, device="cuda")  # VGGT takes a batch of sequences
        status, notes, peak, rt = "ok", "", None, None
        t0 = time.perf_counter()
        try:
            with torch.no_grad(), torch.autocast(device_type="cuda", dtype=dtype):
                model(x)
            torch.cuda.synchronize()
            rt = round(time.perf_counter() - t0, 2)
            peak = round(torch.cuda.max_memory_allocated() / 2**30, 2)
        except torch.cuda.OutOfMemoryError as e:
            status, notes = "oom", str(e).splitlines()[0][:200]
            rt = round(time.perf_counter() - t0, 2)
        except Exception as e:  # record any other failure too
            status, notes = "error", f"{type(e).__name__}: {str(e).splitlines()[0][:200]}"
            rt = round(time.perf_counter() - t0, 2)
        finally:
            del x
            torch.cuda.empty_cache()

        frac = None if peak is None else round(peak / device_gb, 3)
        if status == "ok" and frac is not None and frac > 0.90:
            notes = f"peak {frac:.0%} of device memory: above the 90% rule"
        row = {
            "run_id": next_run_id(a.runs_csv),
            "date": dt.date.today().isoformat(),
            "tag": a.tag,
            "method": "A-memory",
            "seq": "random",
            "window_images": n,
            "status": status,
            "peak_gpu_gb": "" if peak is None else peak,
            "runtime_s": "" if rt is None else rt,
            "gpu": gpu,
            "notes": notes,
            "commit": commit,
        }
        append_run(a.runs_csv, row)
        print(row, flush=True)
        if status != "ok":
            break  # larger sizes cannot fit either; the failure is logged above


if __name__ == "__main__":
    sys.exit(main())
