#!/usr/bin/env python3
"""Turn one ESS-IO clip into the recording format of this repository (docs/E1_ESSIO.md).

    python vggt_bench/essio_prepare.py --root essio/00_inside_out --seq Left1Dil --out rec/Left1Dil

Writes left.mp4 and right.mp4 (rectified, lossless), calibration.json, timestamps.csv and trajectory.txt.
trajectory.txt is the reference of the LEFT RECTIFIED camera at the image times. Image times outside the
reference, or in a gap longer than 6 ms, get no line. Needs ffmpeg with libx264rgb.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation as R, Slerp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common as C  # noqa: E402

SIZE, MAX_GAP_NS = (1280, 800), 6_500_000


def read_rig(yaml_text):
    """Intrinsics, distortion (OpenCV order) and the pose of the right camera in the left one."""
    v = lambda cam, k: float(re.search(rf"^Camera{cam}\.{k}:\s*([-\d.eE+]+)", yaml_text, re.M)[1])
    K = [np.array([[v(c, "fx"), 0, v(c, "cx")], [0, v(c, "fy"), v(c, "cy")], [0, 0, 1]]) for c in (1, 2)]
    D = [np.array([v(c, k) for k in ("k1", "k2", "p1", "p2", "k3", "k4", "k5", "k6")]) for c in (1, 2)]
    T = np.array([float(x) for x in re.search(r"T_c1_c2.*?data:\s*\[(.*?)\]", yaml_text, re.S)[1].split(",")]).reshape(4, 4)
    return K, D, T


def rectify(K, D, T_left_right):
    """Rotations into the rectified frames, the common camera matrix and the baseline in metres."""
    A = np.linalg.inv(T_left_right)  # OpenCV wants right_from_left
    R1, R2, P1, P2, *_ = cv2.stereoRectify(K[0], D[0], K[1], D[1], SIZE, A[:3, :3].copy(), A[:3, 3:].copy(), flags=cv2.CALIB_ZERO_DISPARITY, alpha=0)
    assert np.allclose(P1[:3, :3], P2[:3, :3]) and P2[0, 3] < 0
    return (R1, R2), P1[:3, :3], float(-P2[0, 3] / P2[0, 0])


def read_reference(path):
    """Times stay integers, in nanoseconds. Order of the quaternion: x y z w."""
    t, v = [], []
    for line in open(path):
        f = line.split()
        if f and not f[0].startswith("#"):
            whole, _, rest = f[0].partition(".")
            assert not rest.strip("0")
            t.append(int(whole))
            v.append([float(x) for x in f[1:8]])
    t, v = np.array(t, np.int64), np.array(v)
    assert (np.diff(t) > 0).all()
    return t, v[:, :3], R.from_quat(v[:, 3:])


def reference_at(t, p, q, at):
    """Linear position and SLERP rotation between neighbours. Returns a mask of the times that have a reference."""
    k = np.searchsorted(t, at, side="right") - 1
    ok = (k >= 0) & ((k + 1 < len(t)) | (at == t[-1]))
    k = np.clip(k, 0, len(t) - 2)
    ok &= (t[k + 1] - t[k]) <= MAX_GAP_NS
    w = np.clip((at - t[k]) / (t[k + 1] - t[k]), 0, 1)[:, None]
    s = (t - t[0]).astype(float)
    return p[k] * (1 - w) + p[k + 1] * w, Slerp(s, q)(np.clip((at - t[0]).astype(float), 0, s[-1])), ok


def to_rectified(q, R1):
    """world_from_camera to world_from_rectified camera. The camera centre does not move."""
    return q * R.from_matrix(R1.T)


def write_video(files, maps, dst, fps):
    """Rectified frames as lossless RGB H.264. Read back and compared, because the whole experiment depends on it."""
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{SIZE[0]}x{SIZE[1]}", "-r", str(fps), "-i", "-",
           "-c:v", "libx264rgb", "-qp", "0", "-preset", "veryfast", str(dst)]
    frames = lambda: (cv2.remap(cv2.imread(str(f)), *maps, interpolation=cv2.INTER_LINEAR) for f in files)
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as p:
        for im in frames():
            assert im.shape == (SIZE[1], SIZE[0], 3)
            p.stdin.write(im.tobytes())
        p.stdin.close()
        assert p.wait() == 0
    cap = cv2.VideoCapture(str(dst))
    for im in frames():
        ok, back = cap.read()
        assert ok and (back == im).all(), f"{dst} is not lossless"
    assert not cap.read()[0]


def main():
    ap = argparse.ArgumentParser()
    for k in ("root", "out"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    ap.add_argument("--seq", required=True)
    a = ap.parse_args()
    cam, a.out = a.root / "00_camera_data" / a.seq / "mav0", a.out
    a.out.mkdir(parents=True, exist_ok=False)
    K, D, T = read_rig((a.root / "01_calibration_files/EuRoC_style_cam_dil.yaml").read_text())
    rot, P, baseline = rectify(K, D, T)
    files = [sorted((cam / c / "data").glob("*.png"), key=lambda f: int(f.stem)) for c in ("cam0", "cam1")]
    times = np.array([int(f.stem) for f in files[0]], np.int64)
    assert [f.name for f in files[0]] == [f.name for f in files[1]], "left and right images differ"
    for i, side in enumerate(("left", "right")):
        maps = cv2.initUndistortRectifyMap(K[i], D[i], rot[i], P, SIZE, cv2.CV_32F)
        write_video(files[i], maps, a.out / f"{side}.mp4", 20)

    one = dict(fx=P[0, 0], fy=P[1, 1], cx=P[0, 2], cy=P[1, 2], width=SIZE[0], height=SIZE[1], distortion=[0.0] * 12)
    (a.out / "calibration.json").write_text(json.dumps(dict(
        camera_model="ESS-IO dilator camera", images="rectified with the published calibration", fps=20, left=one, right=one, baseline_m=baseline,
        stereo_transform=dict(translation_m=[baseline, 0.0, 0.0], rotation_matrix_3x3_rowmajor=np.eye(3).ravel().tolist())), indent=1))
    ms = [f"{(int(t) - int(times[0])) / 1e6:.6f}" for t in times]  # one common epoch, removed as an integer
    (a.out / "timestamps.csv").write_text("timestamp_ms\n" + "\n".join(ms) + "\n")

    t, p, q = read_reference(a.root / "02_gt_poses" / f"{a.seq}_leftcam.txt")
    pos, quat, ok = reference_at(t, p, q, times)
    M = np.tile(np.eye(4), (len(times), 1, 1))
    M[:, :3, 3], M[:, :3, :3] = pos, to_rectified(quat, rot[0]).as_matrix()
    C.write_trajectory(a.out / "trajectory.txt", [m for m, o in zip(ms, ok) if o], M[ok])
    info = dict(sequence=a.seq, pairs=len(times), with_reference=int(ok.sum()), without_reference=np.flatnonzero(~ok).tolist(), epoch_ns=int(times[0]), focal_px=P[0, 0], baseline_m=baseline,
                extent_m=np.ptp(pos[ok], 0).round(4).tolist(), path_m=round(float(np.linalg.norm(np.diff(pos[ok], axis=0), axis=1).sum()), 4))
    (a.out / "prepare.json").write_text(json.dumps(info, indent=1))
    print(info)


if __name__ == "__main__":
    main()
