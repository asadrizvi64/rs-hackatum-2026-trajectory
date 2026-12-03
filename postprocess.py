#!/usr/bin/env python3
"""VIO output -> submission trajectory.txt (one pose per video frame, left-camera frame).

    python postprocess.py data/seq_11 f_seq_11.txt submit/seq_11/trajectory.txt \
        --calib calib_canonical.json --est-frame imu --stitch

Steps:
  1. read the estimate (ORB-SLAM3 f_*.txt, Basalt/TUM, any 'time tx ty tz qx qy qz qw');
     time unit (s/ms/us/ns) auto-detected against timestamps.csv
  2. IMU/body poses -> LEFT-CAMERA poses: T_w_cam = T_w_imu * T_imu_cam
     (ORB-SLAM3 stereo-inertial and Basalt save IMU-frame poses!)
  3. --stitch: detect map resets (pose jumps) and glue segments back together
  4. fit gravity (world) + accelerometer bias (body) to the tracked trajectory
     (prints |g|: should be ~9.81 - a cheap end-to-end check of extrinsic + time sync)
  5. one pose per frame:
        exact match                -> copy
        gap <= --max-interp-ms     -> linear + SLERP
        larger gap / before / after-> rotation: bias-corrected gyro, end-point matched
                                      position: IMU dead-reckoning from the bordering
                                      pose+velocity (both sides blended inside gaps)
  6. re-anchor so frame 0 is identity (matches GT that starts at identity), write
     'timestamp_ms tx ty tz qx qy qz qw' echoing timestamps.csv strings verbatim
  7. print a gyro-consistency score (no GT needed) to choose between methods per sequence
"""
import argparse
from pathlib import Path

import numpy as np
from scipy.integrate import cumulative_trapezoid as cumtrapz
from scipy.spatial.transform import Rotation as R, Slerp

import common as C


def velocity_at(t, p, i, side, win_ms=150.0):
    """Velocity (m/ms) at index i, quadratic fit over poses within win_ms on one side
    (side=-1 past, +1 future, 0 both). One-sided fits avoid using the gap itself."""
    lo = hi = i
    if side <= 0:
        while lo - 1 >= 0 and t[i] - t[lo - 1] <= win_ms and t[lo] - t[lo - 1] < 60:
            lo -= 1
    if side >= 0:
        while hi + 1 < len(t) and t[hi + 1] - t[i] <= win_ms and t[hi + 1] - t[hi] < 60:
            hi += 1
    if hi - lo < 1:
        return np.zeros(3)
    x = t[lo:hi + 1] - t[i]
    deg = 2 if hi - lo >= 3 else 1
    return np.array([np.polyfit(x, p[lo:hi + 1, k], deg)[-2] for k in range(3)])


class GyroPredictor:
    """Relative camera rotations from the gyro, bias estimated from the trajectory itself."""

    def __init__(self, imu: C.Imu, R_c_i, t_est, T_est):
        om_c = imu.gyro @ R_c_i.T
        sl0 = Slerp(imu.t_ms, C.integrate_gyro(imu.t_ms, om_c))
        inside = (t_est > imu.t_ms[0]) & (t_est < imu.t_ms[-1])
        te, Te = t_est[inside], T_est[inside]
        self.bias = np.zeros(3)
        if len(te) > 10:
            dt = np.diff(te)
            good = dt < 60
            Rt = sl0(te)
            w_g = (Rt[:-1].inv() * Rt[1:]).as_rotvec() / (dt[:, None] / 1000)
            _, w_v = C.body_rates_from_poses(te, Te)
            if good.sum() > 10:
                self.bias = np.median((w_g - w_v)[good], axis=0)
        self.t0, self.t1 = imu.t_ms[0], imu.t_ms[-1]
        self.sl = Slerp(imu.t_ms, C.integrate_gyro(imu.t_ms, om_c, self.bias))

    def relative(self, t_from, t_to):
        a = self.sl(np.clip(np.atleast_1d(t_from), self.t0, self.t1))
        b = self.sl(np.clip(np.atleast_1d(t_to), self.t0, self.t1))
        return a.inv() * b


def fit_gravity_and_acc_bias(imu, T_c_i, te, T, win=15, step=5):
    """Least squares on velocity increments of the IMU point over tracked windows:
        v(t1) - v(t0) = int R_w_i f dt - (int R_w_i dt) b_a + g_w (t1 - t0)
    Returns (g_w, b_a, n_windows). Body-frame bias is separable because the rig rotates."""
    R_ci, t_ci = T_c_i[:3, :3], T_c_i[:3, 3]
    p_i = T[:, :3, 3] + np.einsum("nij,j->ni", T[:, :3, :3], t_ci)
    R_wi = R.from_matrix(T[:, :3, :3] @ R_ci)
    m = (imu.t_ms >= te[0]) & (imu.t_ms <= te[-1])
    ti, fi = imu.t_ms[m], imu.acc[m]
    Rwi_imu = Slerp(te, R_wi)(ti)
    Mi = Rwi_imu.as_matrix()
    af = np.einsum("nij,nj->ni", Mi, fi)
    s = ti / 1000.0
    I_af = np.concatenate([np.zeros((1, 3)), cumtrapz(af, s, axis=0)])
    I_R = np.concatenate([np.zeros((1, 3, 3)), cumtrapz(Mi, s, axis=0)])
    ok_step = np.diff(te) < 60
    A, y = [], []
    for k in range(2, len(te) - win - 2, step):
        k1 = k + win
        if not ok_step[k - 2:k1 + 2].all():
            continue
        v0 = velocity_at(te, p_i, k, 0, 70) * 1000
        v1 = velocity_at(te, p_i, k1, 0, 70) * 1000
        if np.searchsorted(ti, te[k1]) - np.searchsorted(ti, te[k]) < 5:
            continue
        at = lambda Icum, t: np.apply_along_axis(lambda col: np.interp(t, ti, col), 0, Icum.reshape(len(ti), -1))
        dI_af = at(I_af, te[k1]) - at(I_af, te[k])
        dI_R = (at(I_R, te[k1]) - at(I_R, te[k])).reshape(3, 3)
        dt = (te[k1] - te[k]) / 1000.0
        A.append(np.hstack([-dI_R, np.eye(3) * dt]))
        y.append((v1 - v0) - dI_af)
    if len(A) < 10:
        g = -af.mean(0)
        return g, np.zeros(3), 0
    A, y = np.vstack(A), np.concatenate(y)
    x, *_ = np.linalg.lstsq(A, y, rcond=None)
    return x[3:], x[:3], len(A) // 3


def dead_reckon(t_grid_ms, R_wc, f_i, R_ci, g_w, b_a, p0, v0, still=None, from_end=False):
    """Integrate IMU-point position over t_grid starting at its first (or last) sample.
    ZUPT: wherever still[n] is True the velocity is forced to zero (rig is at rest)."""
    s = t_grid_ms / 1000.0
    a = np.einsum("nij,nj->ni", R_wc @ R_ci, f_i - b_a) + g_w
    still = np.zeros(len(s), bool) if still is None else still
    if from_end:
        s, a, still = s[::-1], a[::-1], still[::-1]
    v = np.zeros_like(a)
    p = np.zeros_like(a)
    v[0] = 0.0 if still[0] else v0
    p[0] = p0
    for n in range(1, len(s)):
        dt = s[n] - s[n - 1]
        v[n] = 0.0 if still[n] else v[n - 1] + 0.5 * (a[n] + a[n - 1]) * dt
        p[n] = p[n - 1] + 0.5 * (v[n] + v[n - 1]) * dt
    return p[::-1] if from_end else p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rec", type=Path, help="recording folder (timestamps.csv, imu.csv, calibration.json)")
    ap.add_argument("est", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--calib", type=Path)
    ap.add_argument("--est-frame", choices=["imu", "cam"], default="imu",
                    help="'imu' for ORB-SLAM3 inertial & Basalt, 'cam' for DROID-SLAM / visual-only output")
    ap.add_argument("--quat-order", choices=["xyzw", "wxyz"], default="xyzw")
    ap.add_argument("--time-unit", choices=["auto", "s", "ms", "us", "ns"], default="auto")
    ap.add_argument("--max-interp-ms", type=float, default=100.0, help="gaps up to this: plain interpolation")
    ap.add_argument("--fill-pos", choices=["imu", "hold"], default="imu",
                    help="position in gaps/edges: IMU dead-reckoning or held/linear")
    ap.add_argument("--imu-pos-max-ms", type=float, default=2000.0, help="max dead-reckoning span per side")
    ap.add_argument("--stitch", action="store_true", help="glue segments after detected map resets")
    ap.add_argument("--jump-m", type=float, default=0.25, help="per-step translation that counts as a jump")
    ap.add_argument("--jump-deg", type=float, default=25.0, help="per-step rotation that counts as a jump")
    ap.add_argument("--no-anchor", action="store_true", help="keep the estimate's world frame")
    ap.add_argument("--no-imu", action="store_true")
    ap.add_argument("--gyro-unit", default="deg", choices=["deg", "rad"])
    ap.add_argument("--imu-time-shift-ms", type=float, default=0.0)
    ap.add_argument("--scale", type=float, default=1.0,
                    help="multiply positions (only if calib_check.py shows a CONSISTENT Sim3 scale bias)")
    ap.add_argument("--no-zupt", action="store_true", help="disable zero-velocity updates in dead-reckoning")
    a = ap.parse_args()

    tf, tf_raw = C.load_timestamps(a.rec / "timestamps.csv")
    cal = C.parse_calibration(a.calib or a.rec / "calibration.json")
    T_c_i = cal.T_left_imu
    R_ci, t_ci = T_c_i[:3, :3], T_c_i[:3, 3]

    t_raw, T, _ = C.load_trajectory(a.est, a.quat_order)
    te = C.to_ms(t_raw, tf, a.time_unit)
    order = np.argsort(te, kind="stable")
    te, T = te[order], T[order]
    keep = np.concatenate([[True], np.diff(te) > 1e-6])
    te, T = te[keep], T[keep]
    if a.est_frame == "imu":
        T = T @ C.inv(T_c_i)
    print(f"estimate: {len(te)} poses [{te[0]:.1f}, {te[-1]:.1f}]ms; frames: {len(tf)} [{tf[0]:.1f}, {tf[-1]:.1f}]ms")

    imu = None
    if not a.no_imu and (a.rec / "imu.csv").exists():
        imu = C.load_imu(a.rec / "imu.csv", gyro_unit=a.gyro_unit)
        imu = C.Imu(imu.t_ms + a.imu_time_shift_ms, imu.gyro, imu.acc)
    gp = GyroPredictor(imu, R_ci, te, T) if imu is not None else None
    still = None
    if imu is not None and not a.no_zupt:
        still = C.stationary_mask(imu)
        print(f"stationary (ZUPT) time: {still.sum() / imu.rate_hz:.1f}s of {(imu.t_ms[-1]-imu.t_ms[0])/1000:.1f}s")
    if gp is not None:
        print(f"gyro bias (cam frame) from trajectory: {np.degrees(gp.bias).round(3).tolist()} deg/s")

    # ---- map resets
    dp = np.linalg.norm(np.diff(T[:, :3, 3], axis=0), axis=1)
    dr = np.degrees((R.from_matrix(T[:-1, :3, :3]).inv() * R.from_matrix(T[1:, :3, :3])).magnitude())
    dt = np.diff(te)
    jumps = np.where(((dp > a.jump_m) | (dr > a.jump_deg)) & (dt < 3 * a.max_interp_ms))[0] + 1
    for j in jumps:
        print(f"  jump at t={te[j]:.1f}ms: {dp[j-1]:.3f}m / {dr[j-1]:.1f}deg in {dt[j-1]:.1f}ms"
              + ("  -> stitched" if a.stitch else "  (map reset? use --stitch)"))
        if a.stitch:
            v = velocity_at(te[:j], T[:j, :3, 3], j - 1, -1)
            pred = np.eye(4)
            Rrel = gp.relative(te[j - 1], te[j])[0].as_matrix() if gp else np.eye(3)
            pred[:3, :3] = T[j - 1, :3, :3] @ Rrel
            pred[:3, 3] = T[j - 1, :3, 3] + v * (te[j] - te[j - 1])
            T[j:] = (pred @ C.inv(T[j])) @ T[j:]

    use_imu_pos = imu is not None and a.fill_pos == "imu"
    if use_imu_pos:
        g_w, b_a, nwin = fit_gravity_and_acc_bias(imu, T_c_i, te, T)
        print(f"gravity fit ({nwin} windows): |g|={np.linalg.norm(g_w):.3f} m/s^2 (expect 9.81), "
              f"acc bias {b_a.round(3).tolist()} m/s^2")
        if abs(np.linalg.norm(g_w) - 9.81) > 0.5:
            print("  WARNING: |g| far from 9.81 -> extrinsic / time offset / est-frame wrong; falling back to hold")
            use_imu_pos = False

    # ---- resample
    p = T[:, :3, 3]
    p_i = p + np.einsum("nij,j->ni", T[:, :3, :3], t_ci)       # IMU-point positions
    Rs = R.from_matrix(T[:, :3, :3])
    out = np.tile(np.eye(4), (len(tf), 1, 1))
    src = np.array(["?"] * len(tf), dtype=object)
    idx = np.searchsorted(te, tf)
    near = np.clip(idx, 0, len(te) - 1)
    near = np.where((idx > 0) & (np.abs(te[np.clip(idx - 1, 0, None)] - tf) < np.abs(te[near] - tf)), idx - 1, near)
    exact = np.abs(te[near] - tf) < 0.5
    out[exact], src[exact] = T[near[exact]], "exact"

    pending = np.where(~exact)[0]
    small = [k for k in pending if 0 < idx[k] < len(te) and te[idx[k]] - te[idx[k] - 1] <= a.max_interp_ms]
    for k in small:
        out[k] = C.interp_poses(te[[idx[k] - 1, idx[k]]], T[[idx[k] - 1, idx[k]]], tf[[k]])[0]
        src[k] = "interp"
    big = sorted(set(pending) - set(small))
    # group frames by the interval they fall into: (a_index or None, b_index or None)
    groups = {}
    for k in big:
        i = idx[k]
        key = (i - 1 if i > 0 else None, i if i < len(te) else None)
        groups.setdefault(key, []).append(k)
    for (ia, ib), ks in groups.items():
        ks = np.array(ks)
        tq = tf[ks]
        # rotation
        if gp is None:
            if ia is not None and ib is not None:
                Rk = Slerp(te[[ia, ib]], Rs[[ia, ib]])(tq)
            else:
                Rk = Rs[[ia if ia is not None else ib] * len(ks)]
        elif ia is not None and ib is not None:
            sfrac = (tq - te[ia]) / (te[ib] - te[ia])
            delta = ((Rs[ia] * gp.relative(te[ia], te[ib])[0]).inv() * Rs[ib]).as_rotvec()
            Rk = Rs[ia] * gp.relative(te[ia], tq) * R.from_rotvec(sfrac[:, None] * delta)
        else:
            e = ia if ia is not None else ib
            Rk = Rs[e] * gp.relative(te[e], tq)
        Rk_m = Rk.as_matrix()
        # position
        pos = np.zeros((len(ks), 3))
        if use_imu_pos:
            lo = te[ia] if ia is not None else tq.min()
            hi = te[ib] if ib is not None else tq.max()
            mi = (imu.t_ms > lo) & (imu.t_ms < hi)
            grid = np.unique(np.concatenate([[lo, hi], imu.t_ms[mi], tq]))
            f = np.stack([np.interp(grid, imu.t_ms, imu.acc[:, j]) for j in range(3)], 1)
            if gp is not None and ia is not None and ib is not None:
                sg = (grid - te[ia]) / (te[ib] - te[ia])
                Rg = Rs[ia] * gp.relative(te[ia], grid) * R.from_rotvec(sg[:, None] * delta)
            elif gp is not None:
                Rg = Rs[e] * gp.relative(te[e], grid)
            Rg_m = Rg.as_matrix()
            st = None if still is None else np.interp(grid, imu.t_ms, still.astype(float)) > 0.5
            sel = np.searchsorted(grid, tq)
            fwd = bwd = None
            if ia is not None:
                fwd = dead_reckon(grid, Rg_m, f, R_ci, g_w, b_a, p_i[ia], velocity_at(te, p_i, ia, -1) * 1000, st)
                fwd = fwd[sel]
            if ib is not None:
                bwd = dead_reckon(grid, Rg_m, f, R_ci, g_w, b_a, p_i[ib], velocity_at(te, p_i, ib, +1) * 1000,
                                  st, from_end=True)
                bwd = bwd[sel]
            if fwd is not None and bwd is not None:
                sfrac = ((tq - te[ia]) / (te[ib] - te[ia]))[:, None]
                w = sfrac ** 2 / (sfrac ** 2 + (1 - sfrac) ** 2)   # trust the nearer anchor (error ~ t^2)
                pos_i = (1 - w) * fwd + w * bwd
                src[ks] = "gap-imu"
            else:
                pos_i = fwd if fwd is not None else bwd
                # beyond --imu-pos-max-ms from the anchor: freeze
                anchor_t = te[ia] if ia is not None else te[ib]
                far = np.abs(tq - anchor_t) > a.imu_pos_max_ms
                if far.any():
                    lim = np.argmin(np.where(far, np.inf, np.abs(tq - anchor_t)))
                    pos_i[far] = pos_i[lim]
                src[ks] = "edge-imu"
            pos = pos_i - np.einsum("nij,j->ni", Rk_m, t_ci)
        else:
            if ia is not None and ib is not None:
                for j in range(3):
                    pos[:, j] = np.interp(tq, te[[ia, ib]], p[[ia, ib], j])
                src[ks] = "gap-lin"
            else:
                pos[:] = p[ia if ia is not None else ib]
                src[ks] = "edge-hold"
        out[ks, :3, :3] = Rk_m
        out[ks, :3, 3] = pos

    if not a.no_anchor:   # cosmetic: the scorer's SE3 alignment absorbs any rigid world offset
        out = C.inv(out[0]) @ out
    if a.scale != 1.0:
        out[:, :3, 3] *= a.scale
        print(f"applied scale correction x{a.scale:.4f}")

    a.out.parent.mkdir(parents=True, exist_ok=True)
    C.write_trajectory(a.out, tf_raw, out)
    kinds, counts = np.unique(src.astype(str), return_counts=True)
    print("frame sources: " + ", ".join(f"{k}={c} ({100*c/len(tf):.1f}%)" for k, c in zip(kinds, counts)))
    if imu is not None:
        m = C.gyro_consistency(imu, R_ci, tf, out)
        print(f"gyro consistency: residual {m['gyro_resid_rms_dps']:.2f} deg/s "
              f"(signal {m['gyro_signal_rms_dps']:.1f}), |rate| corr {m['rate_magnitude_corr']:.3f}")
    print(f"wrote {a.out} ({len(tf)} lines)")


if __name__ == "__main__":
    main()
