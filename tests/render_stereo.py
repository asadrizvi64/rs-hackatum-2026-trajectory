#!/usr/bin/env python3
"""Render a photo-textured stereo recording in the challenge format with exact ground truth.

    python tests/render_stereo.py /tmp/rend/seq01 --seconds 15

Scene: back wall, tilted box face and floor with multi-scale noise texture (SIFT-friendly).
Cameras: 640x480, radtan distortion, ~50 mm baseline with a small rotation, 30 fps, mp4 (lossy).
Writes left.mp4, right.mp4, timestamps.csv (ms), calibration.json (non-canonical schema),
trajectory.txt (LEFT camera pose, identity at frame 0). Tests conventions end to end:
distortion, rig direction, cam_from_world inversion, metric scale, timestamps.
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation as R

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as C  # noqa: E402

W, H = 640, 480
K_L = np.array([[500.0, 0, 322.5], [0, 501.0, 238.0], [0, 0, 1]])
K_R = np.array([[502.0, 0, 318.0], [0, 503.0, 241.5], [0, 0, 1]])
D_L = np.array([-0.08, 0.02, 0.0005, -0.0003, 0.0])
D_R = np.array([-0.075, 0.018, -0.0004, 0.0002, 0.0])
T_L_R = C.se3(R.from_euler("xyz", [0.2, -0.3, 0.1], degrees=True), [0.0502, 0.0004, -0.0003])  # right pose in left


def texture(seed, size=2048):
    rng = np.random.default_rng(seed)
    tex = np.zeros((size, size), np.float32)
    for sigma, w in [(1.5, 0.35), (4, 0.3), (12, 0.2), (40, 0.15)]:
        n = rng.standard_normal((size, size)).astype(np.float32)
        n = cv2.GaussianBlur(n, (0, 0), sigma)
        tex += w * n / (n.std() + 1e-6)
    tex = (tex - tex.min()) / (tex.max() - tex.min())
    return (40 + 180 * tex).astype(np.float32)


# planes: origin o, in-plane axes e1,e2 (unit), extents (m), texture
def make_planes():
    def plane(o, e1, e2, w, h, seed, shade):
        e1, e2 = np.asarray(e1, float), np.asarray(e2, float)
        e1 /= np.linalg.norm(e1)
        e2 /= np.linalg.norm(e2)
        return {"o": np.asarray(o, float), "e1": e1, "e2": e2, "n": np.cross(e1, e2), "w": w, "h": h,
                "tex": texture(seed), "shade": shade}
    a = np.radians(35)
    return [
        plane([-1.5, -1.2, 1.2], [1, 0, 0], [0, 1, 0], 3.0, 2.0, 1, 1.0),             # back wall z=1.2
        plane([0.05, -0.15, 0.62], [np.cos(a), 0, -np.sin(a)], [0, 1, 0], 0.4, 0.4, 2, 0.85),  # tilted box face
        plane([-1.5, 0.45, 0.15], [1, 0, 0], [0, 0, 1], 3.0, 1.2, 3, 0.7),            # floor y=0.45 (y down)
    ]


def pose_w_c(t):
    """Hand-held sweep in front of the wall (world = initial left camera, z forward, y down)."""
    p = np.array([0.16 * np.sin(0.55 * t) + 0.03 * np.sin(2.1 * t),
                  0.05 * np.sin(0.8 * t + 0.4) + 0.0015 * np.sin(2 * np.pi * 7 * t),
                  0.10 * np.sin(0.45 * t + 1.0) - 0.10 * np.sin(1.0)])
    eul = np.radians([12 * np.sin(0.5 * t + 0.3), 8 * np.sin(0.65 * t), 5 * np.sin(0.9 * t + 1.2)])
    Rw = R.from_euler("yxz", eul)
    return C.se3(Rw, p)


def rays(K, D):
    u, v = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    pts = np.stack([u.ravel(), v.ravel()], 1).reshape(-1, 1, 2)
    n = cv2.undistortPoints(pts, K, D).reshape(H, W, 2)
    return np.dstack([n, np.ones((H, W), np.float32)])


def render(T_w_c, ray, planes, rng):
    Rw, c = T_w_c[:3, :3], T_w_c[:3, 3]
    d = ray @ Rw.T
    img = np.full((H, W), 20.0, np.float32)
    depth = np.full((H, W), np.inf, np.float32)
    for pl in planes:
        denom = d @ pl["n"]
        t = ((pl["o"] - c) @ pl["n"]) / np.where(np.abs(denom) < 1e-9, 1e-9, denom)
        P = c + t[..., None] * d
        uu = (P - pl["o"]) @ pl["e1"]
        vv = (P - pl["o"]) @ pl["e2"]
        ok = (t > 0) & (uu >= 0) & (uu <= pl["w"]) & (vv >= 0) & (vv <= pl["h"]) & (t < depth)
        S = pl["tex"].shape[0] - 1
        mx = (uu / pl["w"] * S).astype(np.float32)
        my = (vv / pl["h"] * S).astype(np.float32)
        val = cv2.remap(pl["tex"], mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        img = np.where(ok, val * pl["shade"], img)
        depth = np.where(ok, t, depth)
    img += rng.normal(0, 1.5, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--seconds", type=float, default=15.0)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(a.seed)
    planes = make_planes()
    rL, rR = rays(K_L, D_L), rays(K_R, D_R)
    n = int(a.seconds * 30)
    t0 = 1732780000000.0
    ts = t0 + np.arange(n) * 1000 / 30 + rng.uniform(-0.3, 0.3, n)
    ts_str = [f"{x:.3f}" for x in ts]
    tsec = (ts - t0) / 1000
    vw = {s: cv2.VideoWriter(str(out / f"{s}.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 30, (W, H)) for s in ("left", "right")}
    T_wc = np.array([pose_w_c(x) for x in tsec])
    for k in range(n):
        L = render(T_wc[k], rL, planes, rng)
        Rimg = render(T_wc[k] @ T_L_R, rR, planes, rng)
        vw["left"].write(cv2.cvtColor(L, cv2.COLOR_GRAY2BGR))
        vw["right"].write(cv2.cvtColor(Rimg, cv2.COLOR_GRAY2BGR))
    for v in vw.values():
        v.release()
    (out / "timestamps.csv").write_text("timestamp_ms\n" + "".join(f"{s}\n" for s in ts_str))
    C.write_trajectory(out / "trajectory.txt", ts_str, C.inv(T_wc[0]) @ T_wc)
    cam = lambda K, D: {"fx": K[0, 0], "fy": K[1, 1], "cx": K[0, 2], "cy": K[1, 2],
                        "distortion_model": "radtan", "distortion_coeffs": D[:4].tolist()}
    calib = {"left_camera": cam(K_L, D_L), "right_camera": cam(K_R, D_R),
             "image_width": W, "image_height": H,
             "stereo_extrinsics": {"rotation": T_L_R[:3, :3].tolist(), "translation": T_L_R[:3, 3].tolist()},
             "T_imu_to_left": {"rotation": np.eye(3).tolist(), "translation": [0, 0, 0]}}
    (out / "calibration.json").write_text(json.dumps(calib, indent=2))
    ext = np.ptp(T_wc[:, :3, 3], axis=0)
    print(f"rendered {n} stereo frames -> {out}; motion extent {np.round(ext, 3).tolist()} m")


if __name__ == "__main__":
    main()
