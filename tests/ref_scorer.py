"""Independent reference scorer. Shares NO code with vio_kit (no common.py, no scipy Rotation).

Official rule: carry missing poses forward; one rigid SE(3) fitted on positions over all
frames (no scale); apply the same rotation to orientations; report position and angle error.

Alignment here uses Horn's closed-form quaternion method (1987), not SVD/Umeyama, so a bug
in one is unlikely to be repeated in the other.
"""
import numpy as np


def read_traj(path):
    t, p, q = [], [], []
    for line in open(path):
        f = line.replace(",", " ").split()
        if not f or f[0].startswith("#"):
            continue
        try:
            v = [float(x) for x in f[:8]]
        except ValueError:          # header row
            continue
        t.append(v[0]); p.append(v[1:4]); q.append(v[4:8])   # q in x y z w
    q = np.array(q)
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    return np.array(t), np.array(p), q


def qmul(a, b):
    """Hamilton product, x y z w order."""
    ax, ay, az, aw = a.T; bx, by, bz, bw = b.T
    return np.stack([aw*bx + ax*bw + ay*bz - az*by,
                     aw*by - ax*bz + ay*bw + az*bx,
                     aw*bz + ax*by - ay*bx + az*bw,
                     aw*bw - ax*bx - ay*by - az*bz], axis=-1)


def horn(src, dst):
    """Rotation quaternion (xyzw) and t minimising sum |dst - (R src + t)|^2, no scale."""
    ms, md = src.mean(0), dst.mean(0)
    S = (src - ms).T @ (dst - md)          # S[a,b] = sum src_a dst_b
    Sxx, Sxy, Sxz = S[0]; Syx, Syy, Syz = S[1]; Szx, Szy, Szz = S[2]
    N = np.array([[Sxx+Syy+Szz, Syz-Szy,      Szx-Sxz,      Sxy-Syx],
                  [Syz-Szy,     Sxx-Syy-Szz,  Sxy+Syx,      Szx+Sxz],
                  [Szx-Sxz,     Sxy+Syx,     -Sxx+Syy-Szz,  Syz+Szy],
                  [Sxy-Syx,     Szx+Sxz,      Syz+Szy,     -Sxx-Syy+Szz]])
    w, V = np.linalg.eigh(N)
    qw, qx, qy, qz = V[:, -1]               # Horn's eigenvector is (w, x, y, z)
    q = np.array([qx, qy, qz, qw])
    Rm = rotmat(q[None])[0]
    return q, Rm, md - Rm @ ms


def rotmat(q):
    x, y, z, w = q.T
    return np.stack([np.stack([1-2*(y*y+z*z), 2*(x*y-z*w),   2*(x*z+y*w)], -1),
                     np.stack([2*(x*y+z*w),   1-2*(x*x+z*z), 2*(y*z-x*w)], -1),
                     np.stack([2*(x*z-y*w),   2*(y*z+x*w),   1-2*(x*x+y*y)], -1)], axis=-2)


def carry_forward(t_gt, t_est):
    """For each GT time, index of the last estimate with t <= t_gt (+0.5 ms slack). Loop on purpose."""
    idx, j, filled = [], 0, 0
    for tg in t_gt:
        while j + 1 < len(t_est) and t_est[j + 1] <= tg + 0.5:
            j += 1
        if abs(t_est[j] - tg) > 0.5:
            filled += 1
        idx.append(j)
    return np.array(idx), filled


def score(gt_path, est_path, align=True):
    tg, pg, qg = read_traj(gt_path)
    te, pe, qe = read_traj(est_path)
    idx, filled = carry_forward(tg, te)
    pe, qe = pe[idx], qe[idx]
    if align:
        qa, Ra, ta = horn(pe, pg)
    else:
        qa, Ra, ta = np.array([0, 0, 0, 1.0]), np.eye(3), np.zeros(3)
    pa = pe @ Ra.T + ta
    e = np.linalg.norm(pa - pg, axis=1)
    qal = qmul(np.repeat(qa[None], len(qe), 0), qe)
    qgi = qg * np.array([-1, -1, -1, 1.0])                  # conjugate = inverse for unit q
    rel = qmul(qgi, qal)                                     # q_gt^-1 * q_aligned
    # atan2 form: accurate near zero angle (arccos of a dot product is not)
    ang = np.degrees(2 * np.arctan2(np.linalg.norm(rel[:, :3], axis=1), np.abs(rel[:, 3])))
    return {"pos_rmse_mm": 1000 * np.sqrt(np.mean(e**2)), "pos_mean_mm": 1000 * e.mean(),
            "pos_p95_mm": 1000 * np.percentile(e, 95), "pos_max_mm": 1000 * e.max(),
            "rot_rmse_deg": np.sqrt(np.mean(ang**2)), "rot_mean_deg": ang.mean(),
            "n_gt": len(tg), "carried": filled, "err_mm": 1000 * e, "ang_deg": ang}
