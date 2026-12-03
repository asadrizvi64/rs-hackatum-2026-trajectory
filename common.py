"""Shared helpers for the R&S hackathon VIO kit.

Conventions used everywhere in this kit (write them on the whiteboard):
  * T_a_b is a 4x4 pose that maps points expressed in frame b into frame a
    (p_a = T_a_b @ p_b). So T_w_c is "camera pose in world".
  * Quaternions are scalar-last (qx qy qz qw), like the submission format and scipy.
  * Internal time unit is milliseconds (float64), like timestamps.csv / imu.csv.
  * Canonical calibration (see parse_calibration):
        T_left_imu   = pose of the IMU in the left-camera frame  (maps IMU pts -> left cam)
        T_left_right = pose of the right camera in the left-camera frame
"""
from __future__ import annotations

import csv
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R, Slerp

G = 9.80665

# --------------------------------------------------------------------------- SE(3)


def se3(rot: np.ndarray | R, t) -> np.ndarray:
    T = np.eye(4)
    T[:3, :3] = rot.as_matrix() if isinstance(rot, R) else np.asarray(rot)
    T[:3, 3] = np.asarray(t, dtype=float).reshape(3)
    return T


def inv(T: np.ndarray) -> np.ndarray:
    """Inverse of one (4,4) or a stack (N,4,4) of rigid transforms."""
    Ti = np.zeros_like(T)
    Rt = np.swapaxes(T[..., :3, :3], -1, -2)
    Ti[..., :3, :3] = Rt
    Ti[..., :3, 3] = -np.einsum("...ij,...j->...i", Rt, T[..., :3, 3])
    Ti[..., 3, 3] = 1.0
    return Ti


def poses_from_tq(t: np.ndarray, q_xyzw: np.ndarray) -> np.ndarray:
    T = np.tile(np.eye(4), (len(t), 1, 1))
    T[:, :3, :3] = R.from_quat(q_xyzw).as_matrix()
    T[:, :3, 3] = t
    return T


def tq_from_poses(T: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    q = R.from_matrix(T[:, :3, :3]).as_quat()
    # hemisphere continuity: avoids sign flips that some evaluators/plots dislike
    for i in range(1, len(q)):
        if np.dot(q[i], q[i - 1]) < 0:
            q[i] = -q[i]
    return T[:, :3, 3].copy(), q


def is_identity(T: np.ndarray, tol_t=1e-6, tol_r_deg=1e-4) -> bool:
    ang = np.degrees(R.from_matrix(T[:3, :3]).magnitude())
    return np.linalg.norm(T[:3, 3]) < tol_t and ang < tol_r_deg


def interp_poses(t_src: np.ndarray, T_src: np.ndarray, t_dst: np.ndarray) -> np.ndarray:
    """Linear position + SLERP rotation. t_dst must lie inside [t_src[0], t_src[-1]]."""
    slerp = Slerp(t_src, R.from_matrix(T_src[:, :3, :3]))
    out = np.tile(np.eye(4), (len(t_dst), 1, 1))
    out[:, :3, :3] = slerp(t_dst).as_matrix()
    for k in range(3):
        out[:, k, 3] = np.interp(t_dst, t_src, T_src[:, k, 3])
    return out


# --------------------------------------------------------------------------- time units


def to_ms(t_raw: np.ndarray, reference_ms: np.ndarray | None = None, unit: str = "auto") -> np.ndarray:
    """Convert a timestamp column to ms. 'auto' picks the scale that overlaps reference_ms best."""
    scales = {"s": 1e3, "ms": 1.0, "us": 1e-3, "ns": 1e-6}
    t_raw = np.asarray(t_raw, dtype=np.float64)
    if unit != "auto":
        return t_raw * scales[unit]
    if reference_ms is None:
        raise ValueError("unit='auto' needs reference_ms")
    r0, r1 = float(np.min(reference_ms)), float(np.max(reference_ms))
    best, best_score = None, -np.inf
    for name, s in scales.items():
        t = t_raw * s
        overlap = min(r1, t.max()) - max(r0, t.min())
        span = max(r1 - r0, 1e-9)
        # prefer real overlap; break ties with closeness of durations
        score = overlap / span - abs(math.log(max(t.max() - t.min(), 1e-9) / span))
        if score > best_score:
            best, best_score = name, score
    return t_raw * scales[best]


# --------------------------------------------------------------------------- generic table IO


def _sniff_rows(path: Path) -> tuple[list[str] | None, list[list[str]]]:
    """Return (header or None, data rows as string lists). Handles csv / whitespace / '#' headers."""
    lines = [ln.strip() for ln in Path(path).read_text().splitlines() if ln.strip()]
    header = None
    rows = []
    for ln in lines:
        parts = [p for p in re.split(r"[,\s;]+", ln.lstrip("#").strip()) if p != ""]
        if not parts:
            continue
        try:
            [float(p) for p in parts]
            rows.append(parts)
        except ValueError:
            if not rows:  # header only before data
                header = parts
    return header, rows


def load_timestamps(path: Path) -> tuple[np.ndarray, list[str]]:
    """timestamps.csv -> (ms float array, raw strings to echo back verbatim in the submission)."""
    header, rows = _sniff_rows(path)
    col = 0
    if header:
        for i, h in enumerate(header):
            if re.search(r"time|stamp|ts", h, re.I):
                col = i
                break
    # if there are 2 columns like (frame_idx, timestamp) and no header, take the larger-valued one
    if not header and rows and len(rows[0]) > 1:
        vals = np.array([[float(x) for x in r] for r in rows[:50]])
        col = int(np.argmax(vals.max(axis=0)))
    raw = [r[col] for r in rows]
    return np.array([float(x) for x in raw]), raw


@dataclass
class Imu:
    t_ms: np.ndarray        # (N,)
    gyro: np.ndarray        # (N,3) rad/s, IMU frame
    acc: np.ndarray         # (N,3) m/s^2, IMU frame
    notes: list[str] = field(default_factory=list)

    @property
    def rate_hz(self) -> float:
        return 1000.0 / float(np.median(np.diff(self.t_ms)))


def load_imu(path: Path, gyro_unit: str = "deg", acc_unit: str = "auto") -> Imu:
    """imu.csv with columns named like time/ts, acc_x/ax/accel..., gyro_x/gx/gyr/w...

    gyro_unit: 'deg' (challenge spec) or 'rad'. acc_unit: 'auto' | 'ms2' | 'g'.
    Rows with only accel or only gyro (some recorders interleave) are merged by interpolation.
    """
    header, rows = _sniff_rows(path)
    data = np.array([[float(x) for x in r] for r in rows], dtype=np.float64)
    notes = []
    if header and len(header) == data.shape[1]:
        h = [x.lower() for x in header]
        def find(pats):
            for p in pats:
                for i, name in enumerate(h):
                    if re.search(p, name):
                        return i
            return None
        it = find([r"time", r"stamp", r"^ts", r"^t$"])
        ax = [find([rf"acc.*{a}", rf"^a{a}$", rf"lin.*{a}"]) for a in "xyz"]
        gx = [find([rf"gyr.*{a}", rf"^g{a}$", rf"^w{a}$", rf"ang.*{a}", rf"omega.*{a}", rf"rot.*{a}"]) for a in "xyz"]
        if it is None or None in ax or None in gx:
            raise ValueError(f"Could not map IMU columns from header {header}. Edit load_imu().")
        notes.append(f"columns: t={header[it]} acc={[header[i] for i in ax]} gyro={[header[i] for i in gx]}")
    else:
        if data.shape[1] < 7:
            raise ValueError("IMU file has no header and <7 columns; cannot guess layout")
        it, gx, ax = 0, [1, 2, 3], [4, 5, 6]  # EuRoC order guess: t, w, a
        notes.append("no header: assumed t, gyro xyz, acc xyz (EuRoC order) - VERIFY")
    t = data[:, it]
    acc = data[:, ax]
    gyro = data[:, gx]
    order = np.argsort(t, kind="stable")
    t, acc, gyro = t[order], acc[order], gyro[order]
    # merge duplicated timestamps / interleaved NaN rows
    ok_a = np.all(np.isfinite(acc), 1)
    ok_g = np.all(np.isfinite(gyro), 1)
    if not (ok_a.all() and ok_g.all()):
        acc = np.stack([np.interp(t, t[ok_a], acc[ok_a, k]) for k in range(3)], 1)
        gyro = np.stack([np.interp(t, t[ok_g], gyro[ok_g, k]) for k in range(3)], 1)
        notes.append("interleaved/missing samples were interpolated")
    keep = np.concatenate([[True], np.diff(t) > 0])
    if (~keep).any():
        notes.append(f"dropped {(~keep).sum()} duplicate timestamps")
    t, acc, gyro = t[keep], acc[keep], gyro[keep]
    if gyro_unit == "deg":
        gyro = np.radians(gyro)
    acc_norm = float(np.median(np.linalg.norm(acc, axis=1)))
    if acc_unit == "g" or (acc_unit == "auto" and 0.5 < acc_norm < 2.0):
        acc = acc * G
        notes.append(f"accel looked like g (median |a|={acc_norm:.3f}); converted to m/s^2")
    else:
        notes.append(f"accel median |a| = {acc_norm:.3f} (expect ~9.81 m/s^2)")
    return Imu(t, gyro, acc, notes)


def load_trajectory(path: Path, quat_order: str = "xyzw") -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Trajectory text in 'time tx ty tz qx qy qz qw' (TUM / submission / ORB-SLAM3 f_*.txt).

    Returns (raw time as float, T (N,4,4), raw time strings). Use to_ms() for units.
    quat_order='wxyz' for EuRoC-GT-style files (p, qw qx qy qz).
    """
    _, rows = _sniff_rows(path)
    rows = [r for r in rows if len(r) >= 8]
    raw_t = [r[0] for r in rows]
    a = np.array([[float(x) for x in r[:8]] for r in rows], dtype=np.float64)
    q = a[:, 4:8] if quat_order == "xyzw" else a[:, [5, 6, 7, 4]]
    ok = np.all(np.isfinite(a), 1) & (np.linalg.norm(q, axis=1) > 0.5)
    a, q = a[ok], q[ok]
    raw_t = [s for s, k in zip(raw_t, ok) if k]
    return a[:, 0], poses_from_tq(a[:, 1:4], q), raw_t


def write_trajectory(path: Path, time_strings: list[str], T: np.ndarray) -> None:
    t, q = tq_from_poses(T)
    with open(path, "w") as f:
        for s, p, qq in zip(time_strings, t, q):
            f.write(f"{s} {p[0]:.6f} {p[1]:.6f} {p[2]:.6f} {qq[0]:.9f} {qq[1]:.9f} {qq[2]:.9f} {qq[3]:.9f}\n")


# --------------------------------------------------------------------------- calibration


@dataclass
class CamIntr:
    fx: float
    fy: float
    cx: float
    cy: float
    dist: list[float]            # radtan: k1 k2 p1 p2 [k3]; kb4: k1 k2 k3 k4
    model: str = "radtan"        # 'radtan' | 'kb4'

    def K(self) -> np.ndarray:
        return np.array([[self.fx, 0, self.cx], [0, self.fy, self.cy], [0, 0, 1.0]])


@dataclass
class Calib:
    width: int
    height: int
    left: CamIntr
    right: CamIntr
    T_left_right: np.ndarray
    T_left_imu: np.ndarray
    imu_noise: dict = field(default_factory=dict)  # optional: gyro_noise, acc_noise, gyro_walk, acc_walk
    log: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        c = lambda x: {"fx": x.fx, "fy": x.fy, "cx": x.cx, "cy": x.cy, "dist": list(map(float, x.dist)), "model": x.model}
        return {"width": self.width, "height": self.height, "left": c(self.left), "right": c(self.right),
                "T_left_right": self.T_left_right.tolist(), "T_left_imu": self.T_left_imu.tolist(),
                "imu_noise": self.imu_noise}

    @staticmethod
    def from_canonical(d: dict) -> "Calib":
        ci = lambda x: CamIntr(x["fx"], x["fy"], x["cx"], x["cy"], x.get("dist", []), x.get("model", "radtan"))
        return Calib(int(d["width"]), int(d["height"]), ci(d["left"]), ci(d["right"]),
                     np.array(d["T_left_right"], float), np.array(d["T_left_imu"], float), d.get("imu_noise", {}))


def _walk(d, path=()):
    """Pre-order: a parent dict is seen before its children (so siblings like dist stay together)."""
    yield path, d
    if isinstance(d, dict):
        for k, v in d.items():
            yield from _walk(v, path + (str(k),))


def _as_matrix(v) -> np.ndarray | None:
    """Accept 4x4, 3x4, flat 16/12, {R,t}, {rotation,translation}, {q,t}, {px..qw}."""
    if isinstance(v, dict):
        lk = {k.lower(): val for k, val in v.items()}
        if all(k in lk for k in ("px", "py", "pz", "qx", "qy", "qz", "qw")):
            return se3(R.from_quat([lk["qx"], lk["qy"], lk["qz"], lk["qw"]]), [lk["px"], lk["py"], lk["pz"]])
        rk = next((k for k in lk if re.fullmatch(r"r|rot|rotation|rotation_matrix|r_mat", k)), None)
        qk = next((k for k in lk if re.fullmatch(r"q|quat|quaternion|rotation_quat", k)), None)
        tk = next((k for k in lk if re.fullmatch(r"t|trans|translation|position|p", k)), None)
        if tk is None:
            return None
        t = np.array(lk[tk], float).reshape(-1)[:3]
        if rk is not None:
            Rm = np.array(lk[rk], float)
            Rm = Rm.reshape(3, 3) if Rm.size == 9 else R.from_rotvec(Rm.reshape(3)).as_matrix()
            return se3(Rm, t)
        if qk is not None:
            q = lk[qk]
            if isinstance(q, dict):
                q = [q["x"], q["y"], q["z"], q["w"]]
            # assume xyzw; flag if it looks like wxyz (w first and largest is a weak hint)
            return se3(R.from_quat(np.array(q, float)), t)
        return None
    try:
        a = np.array(v, dtype=float)
    except (ValueError, TypeError):
        return None
    if a.size == 16:
        return a.reshape(4, 4)
    if a.size == 12:
        T = np.eye(4)
        T[:3, :] = a.reshape(3, 4)
        return T
    return None


def _as_intrinsics(v) -> CamIntr | None:
    if not isinstance(v, dict):
        return None
    flat = {}
    for p, val in _walk(v):
        if p and not isinstance(val, (dict, list)):
            flat[p[-1].lower()] = val
        elif p and isinstance(val, list):
            flat[p[-1].lower()] = val
    fx = flat.get("fx") or flat.get("f_x") or flat.get("focal_x")
    fy = flat.get("fy") or flat.get("f_y") or flat.get("focal_y")
    cx = flat.get("cx") or flat.get("c_x") or flat.get("ppx") or flat.get("principal_x")
    cy = flat.get("cy") or flat.get("c_y") or flat.get("ppy") or flat.get("principal_y")
    if fx is None:
        for k in ("k", "camera_matrix", "intrinsic_matrix", "intrinsics", "matrix"):
            if k in flat:
                a = np.array(flat[k], float).reshape(-1)
                if a.size == 9:
                    fx, fy, cx, cy = a[0], a[4], a[2], a[5]
                elif a.size == 4:
                    fx, fy, cx, cy = a
                break
    if fx is None:
        return None
    dist = []
    for k in ("dist", "distortion", "distortion_coeffs", "distortion_coefficients", "d", "coeffs", "dist_coeffs"):
        if k in flat and isinstance(flat[k], list):
            dist = [float(x) for x in np.array(flat[k], float).reshape(-1)]
            break
    if not dist and "k1" in flat:
        dist = [float(flat.get(k, 0.0)) for k in ("k1", "k2", "p1", "p2", "k3")]
    model = "radtan"
    mname = str(flat.get("distortion_model", flat.get("model", flat.get("camera_model", "")))).lower()
    if any(s in mname for s in ("equi", "fisheye", "kannala", "kb")):
        model = "kb4"
    return CamIntr(float(fx), float(fy), float(cx), float(cy), dist, model)


def parse_calibration(path: Path) -> Calib:
    """Best-effort parser for an unknown calibration.json schema -> canonical Calib.

    If a file named calib_canonical.json is passed (written by inspect_recording.py and
    hand-checked), it is loaded directly. ALWAYS read the printed log and check it.
    """
    d = json.loads(Path(path).read_text())
    if "T_left_imu" in d and "left" in d:
        return Calib.from_canonical(d)
    log = []
    items = list(_walk(d))
    keyl = lambda p: "/".join(p).lower()

    # --- intrinsics: candidate dicts whose path names left/right
    cams = {}
    for p, v in items:
        intr = _as_intrinsics(v) if isinstance(v, dict) else None
        if intr is None:
            continue
        name = keyl(p)
        side = None
        if re.search(r"left|cam0|camera0|camera_0|cam_0|\bl\b|first", name):
            side = "left"
        elif re.search(r"right|cam1|camera1|camera_1|cam_1|\br\b|second", name):
            side = "right"
        if side and side not in cams:
            cams[side] = intr
            log.append(f"{side} intrinsics from '{'/'.join(p)}': fx={intr.fx:.2f} fy={intr.fy:.2f} cx={intr.cx:.2f} cy={intr.cy:.2f} dist={intr.dist} model={intr.model}")
    if isinstance(d.get("cameras") or d.get("cams"), list):
        lst = d.get("cameras") or d.get("cams")
        for side, v in zip(("left", "right"), lst):
            if side not in cams and (intr := _as_intrinsics(v)):
                cams[side] = intr
                log.append(f"{side} intrinsics from list index")
    if "left" not in cams:
        raise ValueError("Could not find left-camera intrinsics. Write calib_canonical.json by hand (see README).")
    if "right" not in cams:
        cams["right"] = cams["left"]
        log.append("right intrinsics not found -> copied left (OK only if images are rectified)")

    # --- resolution
    W = H = None
    for p, v in items:
        k = p[-1].lower() if p else ""
        if k in ("width", "image_width", "w") and isinstance(v, (int, float)):
            W = int(v)
        if k in ("height", "image_height", "h") and isinstance(v, (int, float)):
            H = int(v)
        if k in ("resolution", "image_size", "size") and isinstance(v, list) and len(np.array(v).reshape(-1)) >= 2:
            W, H = (int(x) for x in np.array(v).reshape(-1)[:2])
    if W is None:
        log.append("resolution not in calibration -> will be read from the video")

    # --- stereo extrinsic
    T_lr = None
    for p, v in items:
        name = keyl(p)
        if "imu" in name:
            continue
        if re.search(r"stereo|right|cam1|t_c1_c2|t_l_r|left_right|lr|extrinsic", name):
            M = _as_matrix(v)
            if M is not None and abs(np.linalg.det(M[:3, :3]) - 1) < 1e-3:
                T_lr = M
                log.append(f"stereo extrinsic from '{'/'.join(p)}' t={np.round(M[:3,3],4).tolist()} (assumed = pose of RIGHT in LEFT)")
                break
    if T_lr is None:
        b = None
        for p, v in items:
            if p and re.search(r"baseline", p[-1], re.I) and isinstance(v, (int, float)):
                b = float(v)
                log.append(f"baseline from '{'/'.join(p)}' = {b}")
                break
        if b is None:
            raise ValueError("No stereo extrinsic or baseline found")
        if b > 1.0:  # probably mm
            log.append(f"baseline {b} > 1 -> assumed millimetres")
            b /= 1000.0
        T_lr = se3(np.eye(3), [abs(b), 0, 0])
    if np.linalg.norm(T_lr[:3, 3]) > 1.0:
        log.append("stereo translation > 1 -> assumed millimetres, scaled to metres")
        T_lr[:3, 3] /= 1000.0
    if T_lr[0, 3] < 0:
        log.append("WARNING: right camera has NEGATIVE x in left frame -> your matrix is probably T_right_left; inverting")
        T_lr = inv(T_lr)

    # --- IMU extrinsic
    T_li = None
    for p, v in items:
        name = keyl(p)
        if "imu" not in name:
            continue
        M = _as_matrix(v)
        if M is None or abs(np.linalg.det(M[:3, :3]) - 1) > 1e-3:
            continue
        # direction from the name: imu_to_cam / T_cam_imu / T_c_i => maps imu->cam = T_left_imu
        if re.search(r"cam.*imu|imu_to_cam|imu2cam|imu_in_cam|c_i\b|left_imu|camera_imu|imu_to_left", name):
            T_li = M
            how = "taken as T_left_imu (imu -> cam)"
        elif re.search(r"imu.*cam|cam_to_imu|cam2imu|cam_in_imu|i_c\b|t_b_c|imu_left|left_to_imu", name):
            T_li = inv(M)
            how = "name suggests T_imu_cam (cam -> imu); inverted"
        else:
            T_li = M
            how = "direction AMBIGUOUS from name; taken as T_left_imu - run inspect convention check"
        if np.linalg.norm(T_li[:3, 3]) > 1.0:
            T_li[:3, 3] /= 1000.0
            how += " (translation mm->m)"
        log.append(f"IMU extrinsic from '{'/'.join(p)}': {how}; t={np.round(T_li[:3,3],4).tolist()}")
        break
    if T_li is None:
        T_li = np.eye(4)
        log.append("WARNING: no IMU extrinsic found -> identity")

    noise = {}
    for p, v in items:
        if not p or not isinstance(v, (int, float)):
            continue
        k = p[-1].lower()
        for canon, pats in {"gyro_noise": [r"gyro.*noise.*dens", r"gyroscope_noise", r"gyr.*noise"],
                            "acc_noise": [r"acc.*noise.*dens", r"accelerometer_noise", r"acc.*noise"],
                            "gyro_walk": [r"gyro.*(walk|random|bias)"], "acc_walk": [r"acc.*(walk|random|bias)"]}.items():
            if canon not in noise and any(re.search(pt, k) for pt in pats):
                noise[canon] = float(v)
    if noise:
        log.append(f"IMU noise params found: {noise}")
    return Calib(W or 0, H or 0, cams["left"], cams["right"], T_lr, T_li, noise, log)


# --------------------------------------------------------------------------- gyro tools


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def integrate_gyro(t_ms: np.ndarray, omega: np.ndarray, bias=np.zeros(3)) -> R:
    """Orientation R_0_k at every IMU sample (frame of omega), trapezoidal rule, starting at identity."""
    dt = np.diff(t_ms) / 1000.0
    w = 0.5 * (omega[1:] + omega[:-1]) - bias
    inc = R.from_rotvec(w * dt[:, None]).as_quat()
    q = np.empty((len(t_ms), 4))
    q[0] = (0, 0, 0, 1)
    cur = (0.0, 0.0, 0.0, 1.0)
    for i in range(len(inc)):
        cur = _qmul(cur, inc[i])
        n = math.sqrt(sum(c * c for c in cur))
        cur = tuple(c / n for c in cur)
        q[i + 1] = cur
    return R.from_quat(q)


def body_rates_from_poses(t_ms: np.ndarray, T_w_b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Angular velocity in body frame (rad/s) between consecutive poses, at midpoints."""
    Rw = R.from_matrix(T_w_b[:, :3, :3])
    rel = (Rw[:-1].inv() * Rw[1:]).as_rotvec()
    dt = np.diff(t_ms)[:, None] / 1000.0
    return 0.5 * (t_ms[1:] + t_ms[:-1]), rel / dt


def gyro_rates_between(imu: Imu, R_c_i: np.ndarray, t_ms: np.ndarray, bias_c=np.zeros(3)) -> np.ndarray:
    """Mean gyro rate (camera frame) between consecutive t_ms, from integrated gyro."""
    om_c = imu.gyro @ R_c_i.T
    Rg = integrate_gyro(imu.t_ms, om_c, bias_c)
    sl = Slerp(imu.t_ms, Rg)
    tt = np.clip(t_ms, imu.t_ms[0], imu.t_ms[-1])
    Rt = sl(tt)
    rel = (Rt[:-1].inv() * Rt[1:]).as_rotvec()
    return rel / (np.diff(t_ms)[:, None] / 1000.0)


def gyro_consistency(imu: Imu, R_c_i: np.ndarray, t_ms: np.ndarray, T_w_c: np.ndarray,
                     max_dt_ms: float = 60.0) -> dict:
    """How well a camera trajectory agrees with the gyro. Lower residual = more plausible trajectory.

    Usable WITHOUT ground truth, e.g. to choose between two VIO outputs per sequence.
    """
    inside = (t_ms > imu.t_ms[0]) & (t_ms < imu.t_ms[-1])
    t, T = t_ms[inside], T_w_c[inside]
    _, w_traj = body_rates_from_poses(t, T)
    w_gyro = gyro_rates_between(imu, R_c_i, t)
    ok = np.diff(t) < max_dt_ms
    w_traj, w_gyro = w_traj[ok], w_gyro[ok]
    bias = np.median(w_gyro - w_traj, axis=0)
    res = w_gyro - bias - w_traj
    g_norm = np.linalg.norm(w_gyro - bias, axis=1)
    corr = float(np.corrcoef(g_norm, np.linalg.norm(w_traj, axis=1))[0, 1]) if len(g_norm) > 3 else float("nan")
    return {"gyro_resid_rms_dps": float(np.degrees(np.sqrt(np.mean(np.sum(res ** 2, 1))))),
            "gyro_signal_rms_dps": float(np.degrees(np.sqrt(np.mean(g_norm ** 2)))),
            "rate_magnitude_corr": corr,
            "bias_cam_dps": np.degrees(bias).round(3).tolist()}


# --------------------------------------------------------------------------- calibration / stationarity helpers


def time_offset_ms(imu: Imu, t_mid: np.ndarray, w_traj: np.ndarray, max_lag: int = 200) -> tuple[int, float]:
    """Lag d (ms) maximising corr(|gyro|(t+d), |traj rate|(t)). Rotation-invariant, so it works
    before the extrinsic is trusted. d > 0 means the IMU clock is late."""
    g = np.linalg.norm(imu.gyro, axis=1)
    win = max(1, int(round(imu.rate_hz / 30)))
    g = np.convolve(g, np.ones(win) / win, mode="same")
    a = np.linalg.norm(w_traj, axis=1)
    best = (0, -2.0)
    for lag in range(-max_lag, max_lag + 1):
        tt = t_mid + lag
        m = (tt > imu.t_ms[0]) & (tt < imu.t_ms[-1])
        if m.sum() < 30:
            continue
        c = np.corrcoef(np.interp(tt[m], imu.t_ms, g), a[m])[0, 1]
        if c > best[1]:
            best = (lag, float(c))
    return best


def kabsch(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """Rotation R minimising sum ||dst - R src||^2 (no translation)."""
    U, _, Vt = np.linalg.svd(dst.T @ src)
    D = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))])
    return U @ D @ Vt


def refine_extrinsic_rotation(imu: Imu, t_ms: np.ndarray, T_w_c: np.ndarray, R_c_i0: np.ndarray,
                              max_dt_ms: float = 60.0) -> tuple[np.ndarray, np.ndarray, int]:
    """Hand-eye rotation from angular velocities: w_cam = R_c_i (w_imu - b).
    Uses GT camera rates vs gyro rates integrated over the same frame intervals.
    Alternates bias / rotation a few times. Returns (R_c_i, bias_imu, n_pairs)."""
    inside = (t_ms > imu.t_ms[0]) & (t_ms < imu.t_ms[-1])
    t, T = t_ms[inside], T_w_c[inside]
    _, w_c = body_rates_from_poses(t, T)
    w_i = gyro_rates_between(imu, np.eye(3), t)          # IMU-frame mean rates per interval
    ok = (np.diff(t) < max_dt_ms) & (np.linalg.norm(w_c, axis=1) > np.radians(5))  # need excitation
    w_c, w_i = w_c[ok], w_i[ok]
    Rci, b = R_c_i0.copy(), np.zeros(3)
    for _ in range(5):
        b = np.median(w_i - w_c @ Rci, axis=0)            # w_i - b = R_ic w_c
        Rci = kabsch(w_i - b, w_c)
    return Rci, b, int(ok.sum())


def stationary_mask(imu: Imu, win_ms: float = 200.0, gyro_std_dps: float = 0.8, acc_std: float = 0.06,
                    gyro_dev_dps: float = 2.0) -> np.ndarray:
    """True where the rig is still: low gyro/accel variability over a window AND low rotation rate
    (relative to the sequence median of still-looking samples, so a gyro bias doesn't break it)."""
    n = max(3, int(round(win_ms / 1000 * imu.rate_hz)))
    k = np.ones(n) / n
    def rstd(x):
        m = np.convolve(x, k, "same")
        return np.sqrt(np.maximum(np.convolve(x * x, k, "same") - m * m, 0))
    gs = np.degrees(np.sqrt(sum(rstd(imu.gyro[:, j]) ** 2 for j in range(3))))
    an = np.linalg.norm(imu.acc, axis=1)
    calm = (gs < gyro_std_dps) & (rstd(an) < acc_std)
    if calm.sum() < n:
        return np.zeros(len(imu.t_ms), bool)
    bias = np.median(imu.gyro[calm], axis=0)
    dev = np.degrees(np.linalg.norm(imu.gyro - bias, axis=1))
    dev = np.convolve(dev, k, "same")
    return calm & (dev < gyro_dev_dps) & (np.abs(an - G) < 0.5)
