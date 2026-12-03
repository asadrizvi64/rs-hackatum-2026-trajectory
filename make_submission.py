#!/usr/bin/env python3
"""Build and VALIDATE submission_task1_<team>.zip (an unreadable or missing file scores 0).

    python make_submission.py --team MyTeam --data data --submit-root work/submit

Official format:
  * one zip, flat, containing only seq11.txt ... seq20.txt (no subfolders)
  * one pose per image frame, timestamps from that recording's timestamps.csv
  * one line per pose: timestamp_ms tx ty tz qx qy qz qw  (metres, unit quaternion, xyzw)
Each file is checked before zipping AND re-read from the finished zip.
Also prints a GT-free health score (gyro residual) per sequence to spot a silently failed one.
"""
import argparse
import io
import zipfile
from pathlib import Path

import numpy as np

import common as C


def validate(text: str, ts_raw: list[str]) -> list[str]:
    errs = []
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) != len(ts_raw):
        errs.append(f"{len(lines)} lines but timestamps.csv has {len(ts_raw)} frames")
    bad_ts = 0
    for i, ln in enumerate(lines):
        f = ln.split()
        if len(f) != 8:
            errs.append(f"line {i+1}: {len(f)} fields (need 8)")
            break
        try:
            v = np.array([float(x) for x in f])
        except ValueError:
            errs.append(f"line {i+1}: not numeric")
            break
        if not np.all(np.isfinite(v)):
            errs.append(f"line {i+1}: NaN/inf")
            break
        if abs(np.linalg.norm(v[4:8]) - 1) > 1e-3:
            errs.append(f"line {i+1}: quaternion norm {np.linalg.norm(v[4:8]):.5f}")
            break
        if np.abs(v[1:4]).max() > 100:
            errs.append(f"line {i+1}: position > 100 m - units?")
            break
        if i < len(ts_raw) and abs(float(f[0]) - float(ts_raw[i])) > 1e-6:
            bad_ts += 1
    if bad_ts:
        errs.append(f"{bad_ts} timestamps differ from timestamps.csv")
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", required=True)
    ap.add_argument("--data", type=Path, required=True, help="folder with seq01..seq20 recordings")
    ap.add_argument("--submit-root", type=Path, required=True, help="holds <seq>/trajectory.txt")
    ap.add_argument("--seqs", default="seq11-seq20", help="range like seq11-seq20, or comma list")
    ap.add_argument("--calib", type=Path)
    ap.add_argument("--out-dir", type=Path, default=Path("."))
    a = ap.parse_args()

    if "-" in a.seqs and "," not in a.seqs:
        lo, hi = a.seqs.split("-")
        pre = lo.rstrip("0123456789")
        width = len(lo) - len(pre)
        seqs = [f"{pre}{k:0{width}d}" for k in range(int(lo[len(pre):]), int(hi[len(pre):]) + 1)]
    else:
        seqs = [s.strip() for s in a.seqs.split(",")]

    ok_all, payload, health = True, {}, {}
    for s in seqs:
        rec, est = a.data / s, a.submit_root / s / "trajectory.txt"
        if not (rec / "timestamps.csv").exists():
            print(f"  !!! {s}: recording folder not found at {rec}")
            ok_all = False
            continue
        if not est.exists():
            print(f"  !!! {s}: MISSING {est}  -> this sequence would score 0")
            ok_all = False
            continue
        _, ts_raw = C.load_timestamps(rec / "timestamps.csv")
        text = est.read_text()
        errs = validate(text, ts_raw)
        if errs:
            ok_all = False
            print(f"  !!! {s}: " + "; ".join(errs))
            continue
        payload[f"{s}.txt"] = text
        try:
            cal = C.parse_calibration(a.calib or rec / "calibration.json")
            imu = C.load_imu(rec / "imu.csv")
            tf, _ = C.load_timestamps(rec / "timestamps.csv")
            _, T, _ = C.load_trajectory(est)
            health[s] = C.gyro_consistency(imu, cal.T_left_imu[:3, :3], tf, T)["gyro_resid_rms_dps"]
        except Exception as e:  # health check must never block packaging
            health[s] = float("nan")
            print(f"  (health check skipped for {s}: {e})")
        print(f"  ok  {s}: {len(ts_raw)} poses, gyro residual {health[s]:.2f} dps")

    if health:
        h = np.array([v for v in health.values() if np.isfinite(v)])
        med = np.median(h) if len(h) else np.nan
        for s, v in health.items():
            if np.isfinite(v) and v > 2 * med:
                print(f"  ??? {s}: gyro residual {v:.2f} dps is >2x the median {med:.2f} - inspect this sequence")

    zpath = a.out_dir / f"submission_task1_{a.team}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in payload.items():
            z.writestr(name, text)
    # re-read from the zip exactly as a grader would
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        assert all("/" not in n for n in names), "subfolder in zip"
        for n in names:
            _, ts_raw = C.load_timestamps(a.data / n[:-4] / "timestamps.csv")
            errs = validate(io.TextIOWrapper(z.open(n)).read(), ts_raw)
            assert not errs, f"{n} invalid after zipping: {errs}"
    print(f"\n{zpath}: {len(names)} files {sorted(names)}")
    print("READY TO SUBMIT" if ok_all and len(names) == len(seqs) else "!!! NOT COMPLETE - fix the lines marked !!!")


if __name__ == "__main__":
    main()
