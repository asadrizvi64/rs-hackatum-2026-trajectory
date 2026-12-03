#!/usr/bin/env python3
"""Hours 0-3 in one command: sanity-check one recording and catch convention traps.

    python inspect_recording.py data/seq_01 --write-canonical calib_canonical.json

Checks: files, frame counts vs timestamps, IMU rate/units/time overlap, calibration parse,
GT first pose (identity? quaternion order?), and - if GT exists - which pose/extrinsic
convention actually matches the gyro, plus the IMU-camera time offset.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation as R

import common as C


def hdr(s):
    print(f"\n=== {s} " + "=" * max(0, 60 - len(s)))


def video_info(p: Path, count: bool):
    cap = cv2.VideoCapture(str(p))
    if not cap.isOpened():
        return None
    info = {"fps": cap.get(cv2.CAP_PROP_FPS), "w": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            "h": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)), "frames_meta": int(cap.get(cv2.CAP_PROP_FRAME_COUNT))}
    if count:
        n = 0
        while cap.grab():
            n += 1
        info["frames_decoded"] = n
    cap.release()
    return info


def saturation_report(x, unit, known):
    """Clipping shows up as several consecutive samples sitting exactly at the max |value|."""
    out = []
    for j, ax in enumerate("xyz"):
        v = np.abs(x[:, j])
        M = v.max()
        at = v >= M * (1 - 1e-6)          # clipped samples repeat the exact same value
        runs = np.diff(np.flatnonzero(np.diff(np.concatenate([[0], at.astype(int), [0]]))))[::2]
        longest = int(runs.max()) if len(runs) else 0
        near = [k for k in known if abs(M - k) / k < 0.03]
        if at.sum() >= 3 or near:
            out.append(f"{ax}: max {M:.1f}{unit}, {int(at.sum())} samples at max (longest run {longest})"
                       + (f", ~= full-scale {near[0]}{unit}" if near else ""))
    return out


def frame_diffs(p: Path):
    cap = cv2.VideoCapture(str(p))
    prev, d = None, []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        g = cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), None, fx=0.25, fy=0.25).astype(np.float32)
        if prev is not None:
            d.append(float(np.abs(g - prev).mean()))
        prev = g
    cap.release()
    return np.array(d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rec", type=Path)
    ap.add_argument("--gyro-unit", default="deg", choices=["deg", "rad"])
    ap.add_argument("--gt-quat-order", default="xyzw", choices=["xyzw", "wxyz"])
    ap.add_argument("--count-frames", action="store_true", help="decode videos fully (slow, exact)")
    ap.add_argument("--check-frames", action="store_true",
                    help="decode both videos: duplicated frames and left/right desync (slow)")
    ap.add_argument("--write-canonical", type=Path, help="write parsed calibration in canonical form here")
    a = ap.parse_args()
    rec = a.rec

    hdr("files")
    for f in ["left.mp4", "right.mp4", "imu.csv", "timestamps.csv", "calibration.json", "trajectory.txt"]:
        print(f"  {'OK ' if (rec / f).exists() else '-- '} {f}")

    hdr("frames")
    tf, tf_raw = C.load_timestamps(rec / "timestamps.csv")
    d = np.diff(tf)
    print(f"  timestamps: {len(tf)}  first={tf_raw[0]}  last={tf_raw[-1]}  duration={(tf[-1]-tf[0])/1000:.2f}s")
    print(f"  dt median={np.median(d):.3f}ms  min={d.min():.3f}  max={d.max():.3f}  (30 FPS = 33.33ms)")
    if (d <= 0).any():
        print("  WARNING: non-increasing timestamps")
    if d.max() > 2.5 * np.median(d):
        print(f"  NOTE: {(d > 1.5*np.median(d)).sum()} dropped-frame gaps in timestamps")
    for v in ["left.mp4", "right.mp4"]:
        info = video_info(rec / v, a.count_frames)
        print(f"  {v}: {info}")
        if info:
            n = info.get("frames_decoded", info["frames_meta"])
            if n != len(tf):
                print(f"  WARNING: {v} has {n} frames vs {len(tf)} timestamps -> to_euroc.py truncates to min")

    if a.check_frames:
        dl, dr = frame_diffs(rec / "left.mp4"), frame_diffs(rec / "right.mp4")
        for name, dd in (("left", dl), ("right", dr)):
            dup = np.flatnonzero(dd < 0.1 * np.median(dd)) + 1
            print(f"  {name}: {len(dup)} near-duplicate frames" + (f" e.g. {dup[:8].tolist()}" if len(dup) else ""))
        n = min(len(dl), len(dr))
        if n > 10:
            c0 = np.corrcoef(dl[:n], dr[:n])[0, 1]
            c1 = max(np.corrcoef(dl[1:n], dr[:n - 1])[0, 1], np.corrcoef(dl[:n - 1], dr[1:n])[0, 1])
            verdict = ("inconclusive (too little motion variation)" if max(c0, c1) < 0.3 else
                       "!!! looks DESYNCED by a frame" if c1 > c0 + 0.05 else "in sync")
            print(f"  L/R motion-energy correlation: same frame {c0:.3f}, shifted by 1 frame {c1:.3f} -> {verdict}")

    hdr("IMU")
    imu = C.load_imu(rec / "imu.csv", gyro_unit=a.gyro_unit)
    for n in imu.notes:
        print("  " + n)
    print(f"  samples={len(imu.t_ms)}  rate~{imu.rate_hz:.1f}Hz  range=[{imu.t_ms[0]:.1f}, {imu.t_ms[-1]:.1f}]ms")
    print(f"  IMU starts {imu.t_ms[0]-tf[0]:+.1f}ms vs first frame, ends {imu.t_ms[-1]-tf[-1]:+.1f}ms vs last frame")
    gdps = np.degrees(np.linalg.norm(imu.gyro, axis=1))
    print(f"  |gyro| deg/s: median={np.median(gdps):.1f}  p99={np.percentile(gdps,99):.1f}  max={gdps.max():.1f}")
    if a.gyro_unit == "deg" and np.percentile(gdps, 99) < 3:
        print("  WARNING: gyro tiny after deg->rad conversion; file may already be rad/s (--gyro-unit rad)")
    for line in saturation_report(np.degrees(imu.gyro), "dps", [125, 250, 500, 1000, 2000]) + \
            saturation_report(imu.acc / C.G, "g", [2, 4, 8, 16]):
        print("  CLIPPING? " + line)
    st = C.stationary_mask(imu)
    print(f"  stationary (ZUPT-able) time: {st.sum() / imu.rate_hz:.1f}s")
    s = imu.t_ms < imu.t_ms[0] + 500
    print(f"  first 0.5s: |gyro|={np.degrees(np.linalg.norm(imu.gyro[s],axis=1)).mean():.2f}deg/s "
          f"(<2 means static start - good for bias init)")
    g_imu = imu.acc[s].mean(0)
    print(f"  gravity (specific force) at start, IMU frame: {np.round(g_imu,2).tolist()}  |.|={np.linalg.norm(g_imu):.2f}")

    hdr("calibration")
    cal = C.parse_calibration(rec / "calibration.json")
    for n in cal.log:
        print("  " + n)
    print("  T_left_imu =\n    " + np.array2string(cal.T_left_imu, precision=4, suppress_small=True, prefix="    "))
    print("  T_left_right =\n    " + np.array2string(cal.T_left_right, precision=4, suppress_small=True, prefix="    "))
    R_c_i = cal.T_left_imu[:3, :3]
    up_cam = R_c_i @ g_imu
    print(f"  gravity at start in LEFT-CAM frame: {np.round(up_cam,2).tolist()} "
          "(OpenCV cam: x right, y down, z forward; held upright -> about [0,-9.8,0])")
    if a.write_canonical:
        a.write_canonical.write_text(json.dumps(cal.to_json(), indent=2))
        print(f"  wrote {a.write_canonical}  <- check it by hand, then pass it as --calib everywhere")

    gt = rec / "trajectory.txt"
    if not gt.exists():
        print("\n(no trajectory.txt: scored sequence, skipping GT checks)")
        return
    hdr("ground truth")
    first = gt.read_text().splitlines()[0]
    print(f"  first line: {first}")
    vals = [float(x) for x in first.replace(",", " ").split()[1:8]]
    if np.allclose(vals[3:7], [1, 0, 0, 0], atol=1e-6):
        print("  !!! quaternion part is (1,0,0,0): file is probably qw-FIRST, rerun with --gt-quat-order wxyz")
    t_raw, T, _ = C.load_trajectory(gt, a.gt_quat_order)
    tg = C.to_ms(t_raw, tf)
    print(f"  poses={len(T)} vs frames={len(tf)};  time unit ok: first GT t - first frame t = {tg[0]-tf[0]:.3f}ms")
    print(f"  first pose is identity: {C.is_identity(T[0])}  -> "
          + ("submission must also start at identity (postprocess.py does this by default)" if C.is_identity(T[0])
             else "GT is in some world frame: scorer probably aligns; ask organisers"))
    p = T[:, :3, 3]
    print(f"  path length={np.linalg.norm(np.diff(p,axis=0),axis=1).sum():.2f}m  extent xyz="
          f"{np.round(p.max(0)-p.min(0),2).tolist()}m")
    match = np.isin(np.round(tg, 3), np.round(tf, 3)).mean()
    print(f"  {100*match:.1f}% of GT timestamps coincide exactly with frame timestamps")

    hdr("convention check (gyro vs GT rotation)")
    t_mid, _ = C.body_rates_from_poses(tg, T)
    hyps = {
        "GT=T_w_cam, extrinsic as parsed": (T, R_c_i),
        "GT=T_w_cam, extrinsic INVERTED": (T, R_c_i.T),
        "GT=T_cam_w (inverse poses), as parsed": (C.inv(T), R_c_i),
        "GT=T_cam_w, extrinsic INVERTED": (C.inv(T), R_c_i.T),
        "GT=T_w_imu (IMU-frame poses)": (T, np.eye(3)),
    }
    _, w0 = C.body_rates_from_poses(tg, T)
    lag, c = C.time_offset_ms(imu, t_mid, w0)
    print(f"  time offset: |gyro|(t{lag:+d}ms) best matches |GT rate|(t), corr={c:.3f}")
    if abs(lag) > 3:
        print(f"  -> IMU clock is {'late' if lag > 0 else 'early'} by {abs(lag)}ms; consider "
              f"to_euroc.py --imu-time-shift-ms {-lag}")
    imu_shift = C.Imu(imu.t_ms - lag, imu.gyro, imu.acc)
    res = []
    for name, (TT, Rci) in hyps.items():
        m = C.gyro_consistency(imu_shift, Rci, tg, TT)
        res.append((m["gyro_resid_rms_dps"], name, m))
    res.sort()
    for r_, name, m in res:
        print(f"  {r_:8.2f} deg/s residual  | {name}   (signal rms {m['gyro_signal_rms_dps']:.1f}, bias {m['bias_cam_dps']})")
    print(f"  => best: {res[0][1]}")
    if res[0][1] != "GT=T_w_cam, extrinsic as parsed":
        print("  !!! FIX THIS FIRST: edit T_left_imu in the canonical calib (or how you read GT) to match the best row")


if __name__ == "__main__":
    main()
