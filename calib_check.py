#!/usr/bin/env python3
"""Same rig in all 20 recordings => systematic errors repeat. Measure them on the 10 GT sequences.

    python calib_check.py --data data --calib calib_canonical.json [--est-root submit] [--write calib_refined.json]

Per GT sequence it estimates
  * IMU-camera time offset           (|gyro| vs |GT rotation rate| cross-correlation)
  * IMU->camera rotation (hand-eye)   (gyro rates vs GT rates, Kabsch) vs the calibrated one
  * Sim3 scale of your estimate      (only with --est-root; scale is NOT corrected by the scorer)
and only recommends a correction if it is consistent across sequences (mean clearly larger than spread).
Be sceptical: a correction that is not consistent is noise, and applying it costs points.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

import common as C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--calib", type=Path, required=True)
    ap.add_argument("--est-root", type=Path)
    ap.add_argument("--gyro-unit", default="deg", choices=["deg", "rad"])
    ap.add_argument("--write", type=Path, help="write canonical calib with the refined IMU rotation")
    a = ap.parse_args()

    cal = C.parse_calibration(a.calib)
    R0 = cal.T_left_imu[:3, :3]
    rows = []
    for gt in sorted(a.data.glob("*/trajectory.txt")):
        rec = gt.parent
        tf, _ = C.load_timestamps(rec / "timestamps.csv")
        t_raw, T, _ = C.load_trajectory(gt)
        tg = C.to_ms(t_raw, tf)
        imu = C.load_imu(rec / "imu.csv", gyro_unit=a.gyro_unit)
        t_mid, w = C.body_rates_from_poses(tg, T)
        lag, corr = C.time_offset_ms(imu, t_mid, w)
        imu_s = C.Imu(imu.t_ms - lag, imu.gyro, imu.acc)
        Rci, b, n = C.refine_extrinsic_rotation(imu_s, tg, T, R0)
        d = R.from_matrix(R0.T @ Rci)
        row = {"seq": rec.name, "lag_ms": lag, "lag_corr": corr, "R_c_i": Rci, "rot_diff_deg": np.degrees(d.magnitude()),
               "pairs": n, "gyro_bias_dps": np.degrees(b)}
        est = a.est_root / rec.name / "trajectory.txt" if a.est_root else None
        if est is not None and est.exists():
            from evaluate import score
            r = score(gt, est)
            row["scale"] = r["sim3_scale"]
            row["score_m"] = r["score_m"]
        rows.append(row)
        print(f"{rec.name:<14} lag {lag:+4d}ms (corr {corr:.3f}) | extrinsic rot diff {row['rot_diff_deg']:.3f} deg "
              f"({n} pairs) | gyro bias {np.round(row['gyro_bias_dps'],2).tolist()} dps"
              + (f" | sim3 scale {row['scale']:.4f}  score {row['score_m']:.4f}m" if "scale" in row else ""))
    if not rows:
        raise SystemExit("no */trajectory.txt under --data")

    n = len(rows)
    print(f"\n=== summary over {n} GT sequences")
    lags = np.array([r["lag_ms"] for r in rows], float)
    print(f"time offset: {lags.mean():+.1f} +/- {lags.std():.1f} ms")
    if np.all(np.abs(lags) >= 3) and lags.std() <= 3:
        print(f"  -> CONSISTENT: use --imu-time-shift-ms {-round(lags.mean())} in to_euroc.py AND postprocess.py")
    else:
        print("  -> no consistent offset; leave at 0")

    Rmean = R.from_matrix(np.stack([r["R_c_i"] for r in rows])).mean()
    spread = np.degrees((Rmean.inv() * R.from_matrix(np.stack([r["R_c_i"] for r in rows]))).magnitude())
    diff = np.degrees(R.from_matrix(R0.T @ Rmean.as_matrix()).magnitude())
    print(f"IMU rotation: mean differs from calibration by {diff:.3f} deg; per-seq spread {spread.mean():.3f} deg")
    consistent_rot = diff > 0.3 and spread.mean() < 0.5 * diff
    print("  -> CONSISTENT: calibrated rotation is off; use --write output as --calib" if consistent_rot
          else "  -> calibration rotation agrees with data within noise; keep it")

    if all("scale" in r for r in rows):
        s = np.array([r["scale"] for r in rows])
        print(f"Sim3 scale of estimates: {s.mean():.4f} +/- {s.std():.4f}")
        if abs(s.mean() - 1) > max(0.003, 2 * s.std() / np.sqrt(n)):
            print(f"  -> CONSISTENT scale bias: postprocess.py --scale {s.mean():.4f} "
                  "(check leave-one-out: it must improve SCORE on most sequences)")
        else:
            print("  -> scale is fine")

    if a.write:
        T = cal.T_left_imu.copy()
        T[:3, :3] = Rmean.as_matrix()
        cal.T_left_imu = T
        a.write.write_text(json.dumps(cal.to_json(), indent=2))
        print(f"wrote {a.write} (rotation refined, translation kept)")


if __name__ == "__main__":
    main()
