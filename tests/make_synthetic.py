#!/usr/bin/env python3
"""Synthetic recording in the challenge layout + a fake ORB-SLAM3-style estimate, for testing the kit.

    python tests/make_synthetic.py /tmp/synth

Writes /tmp/synth/seq_gt/{left,right}.mp4, imu.csv (ms, deg/s, m/s^2), timestamps.csv,
calibration.json (deliberately non-canonical schema), trajectory.txt (left cam, identity start),
and /tmp/synth/f_seq_gt.txt (IMU-frame poses, ns, gravity-aligned world, drift, noise,
missing start, mid gap, and a map reset jump).
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation as R

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as C  # noqa: E402

rng = np.random.default_rng(0)
out = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/synth")
rec = out / "seq_gt"
rec.mkdir(parents=True, exist_ok=True)

T0_MS = 1732712345678.0
DUR = 20.0
R_W_CBASE = np.array([[0, 0, 1], [-1, 0, 0], [0, -1, 0]], float)  # cam looks along world +x, y down


def env(ts):
    """Rig rests for 1 s, then motion ramps in over 1 s (exercises ZUPT)."""
    x = np.clip(ts - 1.0, 0, 1)
    return (x * x * (3 - 2 * x))[:, None]


def pose_w_c(ts):
    """Hand-held-like motion: slow sweeps + 5 Hz tremor, after a static start."""
    ts = np.atleast_1d(ts)
    p = env(ts) * np.stack([0.30 * np.sin(0.7 * ts) + 0.10 * np.sin(2.3 * ts),
                  0.40 * np.sin(0.5 * ts + 1.0) + 0.002 * np.sin(31 * ts),
                  0.15 * np.sin(0.9 * ts + 0.5)], 1)
    eul = env(ts) * np.stack([np.radians(35) * np.sin(0.6 * ts) + np.radians(1.5) * np.sin(2 * np.pi * 5 * ts),
                    np.radians(20) * np.sin(0.8 * ts + 0.3),
                    np.radians(12) * np.sin(1.3 * ts + 1.1)], 1)
    Rw = R.from_euler("zyx", eul) * R.from_matrix(R_W_CBASE)
    return C.poses_from_tq(p, Rw.as_quat())


# IMU pose in the left camera: 90 deg about z plus a small tilt, a few cm offset (non-symmetric on purpose)
T_C_I = C.se3(R.from_euler("zyx", [90, 3, -2], degrees=True), [0.025, -0.004, 0.012])

# ---------------- frames
n = int(DUR * 30)
tf = T0_MS + np.arange(n) * (1000 / 30) + rng.uniform(-0.4, 0.4, n)
tf_s = (tf - T0_MS) / 1000
with open(rec / "timestamps.csv", "w") as f:
    f.write("timestamp_ms\n")
    f.writelines(f"{t:.3f}\n" for t in tf)
tf = np.array([float(f"{t:.3f}") for t in tf])

T_w_c = pose_w_c(tf_s)
T_gt = C.inv(T_w_c[0]) @ T_w_c
C.write_trajectory(rec / "trajectory.txt", [f"{t:.3f}" for t in tf], T_gt)

# ---------------- IMU @200 Hz, starts 0.3 s before first frame
ti = np.arange(-0.3, DUR + 0.2, 1 / 200)
h = 1e-3
T_w_i = lambda s: pose_w_c(s) @ T_C_I
Rm, Rp = R.from_matrix(T_w_i(ti - h)[:, :3, :3]), R.from_matrix(T_w_i(ti + h)[:, :3, :3])
w_i = (Rm.inv() * Rp).as_rotvec() / (2 * h)
P = lambda s: T_w_i(s)[:, :3, 3]
acc_w = (P(ti + h) - 2 * P(ti) + P(ti - h)) / h ** 2
Ri = R.from_matrix(T_w_i(ti)[:, :3, :3])
f_i = Ri.inv().apply(acc_w - np.array([0, 0, -9.81]))
gyro_bias = np.radians([0.5, -0.3, 0.2])
w_meas = w_i + gyro_bias + rng.normal(0, np.radians(0.3), w_i.shape)
a_meas = f_i + rng.normal(0, 0.05, f_i.shape)
with open(rec / "imu.csv", "w") as f:
    f.write("timestamp_ms,acc_x,acc_y,acc_z,gyro_x,gyro_y,gyro_z\n")
    for t, a_, w in zip(ti, a_meas, np.degrees(w_meas)):
        f.write(f"{T0_MS + 1000*t:.3f},{a_[0]:.5f},{a_[1]:.5f},{a_[2]:.5f},{w[0]:.4f},{w[1]:.4f},{w[2]:.4f}\n")

# ---------------- calibration in a "foreign" schema
cam = lambda fx, cx: {"intrinsics": {"fx": fx, "fy": fx + 0.4, "cx": cx, "cy": 240.7},
                      "distortion_coeffs": [-0.05, 0.02, 0.0005, -0.0003, 0.0],
                      "distortion_model": "radtan", "resolution": [640, 480]}
calib = {"left_camera": cam(380.1, 320.2), "right_camera": cam(381.0, 319.5), "baseline": 0.05,
         "T_imu_to_left": {"rotation": T_C_I[:3, :3].tolist(), "translation": T_C_I[:3, 3].tolist()}}
(rec / "calibration.json").write_text(json.dumps(calib, indent=2))

# ---------------- videos (texture only matters for real VIO; here it just has to decode)
for name in ("left.mp4", "right.mp4"):
    vw = cv2.VideoWriter(str(rec / name), cv2.VideoWriter_fourcc(*"mp4v"), 30, (640, 480))
    base = (rng.random((480, 640)) * 255).astype(np.uint8)
    for k in range(n):
        img = cv2.cvtColor(np.roll(base, k, axis=1), cv2.COLOR_GRAY2BGR)
        cv2.putText(img, str(k), (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 255), 3)
        vw.write(img)
    vw.release()

# ---------------- fake ORB-SLAM3 stereo-inertial outputs: f_*.txt, ns, T_w'_imu
t_ns = np.round(tf * 1e6).astype(np.int64)
el = tf_s - tf_s[0]


def fake_run(seed, drift_mps=0.003, drift_dps=0.02, reset=True, start=1.5, name="f_seq_gt.txt"):
    r = np.random.default_rng(seed)
    yaw0 = r.uniform(0, 360)
    T_wp_w = C.se3(R.from_euler("z", yaw0, degrees=True), r.normal(0, 1, 3))   # arbitrary gravity-aligned world
    Te = T_wp_w @ T_w_c @ T_C_I
    dirn = r.normal(0, 1, 3)
    dirn /= np.linalg.norm(dirn)
    drift = np.array([C.se3(R.from_euler("z", drift_dps * e, degrees=True), drift_mps * e * dirn) for e in el])
    Te = drift @ Te
    Te[:, :3, 3] += r.normal(0, 0.003, (n, 3))
    Te[:, :3, :3] = (R.from_rotvec(r.normal(0, np.radians(0.15), (n, 3))) * R.from_matrix(Te[:, :3, :3])).as_matrix()
    keep = (el > start) & ~((el > 8.0) & (el < 9.2))
    if reset:
        m = el > 14.0
        Te[m] = C.se3(R.from_euler("z", 30, degrees=True), [0.8, 0.3, 0.0]) @ Te[m]   # new map frame
    with open(out / name, "w") as f:
        t, q = C.tq_from_poses(Te[keep])
        for s_, p_, qq in zip(t_ns[keep], t, q):
            f.write(f"{s_}.000000 {p_[0]:.9f} {p_[1]:.9f} {p_[2]:.9f} {qq[0]:.9f} {qq[1]:.9f} {qq[2]:.9f} {qq[3]:.9f}\n")
    return keep.sum()


k0 = fake_run(100)
for k in range(1, 5):
    fail = k == 3
    fake_run(100 + k, drift_mps=0.05 if fail else 0.003, drift_dps=1.0 if fail else 0.02,
             reset=(k % 2 == 0), name=f"f_seq_gt_r{k}.txt")
print(f"synthetic recording -> {rec}; fake estimates -> {out}/f_seq_gt*.txt ({k0}/{n} frames; run r3 = failure)")
