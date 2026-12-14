#!/usr/bin/env python3
"""E3: where do B3 and DROID-SLAM disagree on one recording, is it blur, and which jumps belong to the reference?
Rules: docs/E3_SEQ10.md, written before DROID-SLAM was run on seq10.

    python vggt_bench/method_disagreement.py --rec data/seq10 --db database.db --b3 B3.txt --c0 C0.txt --droid run1.txt run2.txt run3.txt --out results/seq10/compare

Without --reference-free it needs the reference of the recording. With it, parts 3 and 4 are left out (docs/E4_SEQ19.md).
Nothing here changes a trajectory or a headline score. Everything that opens the reference is a diagnostic.
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation as R

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import common as C  # noqa: E402
import droid_dev_score as S  # noqa: E402

SPAN = 5              # frames over which the local disagreement is measured
FLAG = 0.10           # share of steps called "disagreement"
JUMP_MM = 5.0         # the reference differs from both methods by more than this in one step ...
AGREE_MM = 1.5        # ... while the two methods agree within this
COS = 0.9             # ... and see the jump in the same direction


def path(p):
    return C.load_trajectory(p)[1]


def to(ref, est):
    """est moved onto ref by one rigid transform, no scale."""
    _, Q, t = S.E.umeyama(est[:, :3, 3], ref[:, :3, 3], False)
    out = est.copy()
    out[:, :3, :3], out[:, :3, 3] = Q @ est[:, :3, :3], est[:, :3, 3] @ Q.T + t
    return out


def steps(T):
    """Motion to the next frame in the axes of the present camera, mm. Independent of any alignment."""
    return 1000 * np.einsum("nji,nj->ni", T[:-1, :3, :3], np.diff(T[:, :3, 3], axis=0))


def picture(rec):
    """Sharpness of every left image: variance of the Laplacian."""
    cap, out = cv2.VideoCapture(str(rec / "left.mp4")), []
    while True:
        ok, im = cap.read()
        if not ok:
            return np.array(out)
        out.append(cv2.Laplacian(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())


def features(db, n):
    """Keypoints of every left image, and its verified matches to the right image of the same moment."""
    c = sqlite3.connect(f"file:{Path(db).resolve().as_posix()}?immutable=1", uri=True)
    name = dict(c.execute("select image_id, name from images"))
    frame = {i: int(x.split("/")[1][:6]) for i, x in name.items()}
    kp, st = np.zeros(n), np.zeros(n)
    for i, r in c.execute("select image_id, rows from keypoints"):
        if name[i].startswith("left"):
            kp[frame[i]] = r
    for p, r in c.execute("select pair_id, rows from two_view_geometries"):
        a, b = p // 2147483647, p % 2147483647
        if a in frame and b in frame and frame[a] == frame[b]:
            st[frame[a]] = r
    return kp, st


def rank(x):
    """0 = smallest value of the recording, 1 = largest."""
    return np.argsort(np.argsort(x, kind="stable"), kind="stable") / (len(x) - 1)


def shift_test(flag, r):
    """Are the flagged frames lower than expected? Circular shifts keep the runs of neighbouring frames together."""
    seen = r[flag].mean()
    null = np.array([r[np.roll(flag, k)].mean() for k in range(15, len(r) - 15)])
    return dict(median_rank=float(np.median(r[flag])), mean_rank=float(seen), p=float((1 + (null <= seen).sum()) / (1 + len(null))))


def runs(flag):
    """Flagged frames as [first, last] blocks, gaps of up to two frames closed."""
    k = np.flatnonzero(flag)
    if not len(k):
        return []
    cut = np.flatnonzero(np.diff(k) > 3)
    return [[int(k[a]), int(k[b])] for a, b in zip(np.r_[0, cut + 1], np.r_[cut, len(k) - 1])]


def main():
    ap = argparse.ArgumentParser()
    for k in ("rec", "db", "b3", "c0", "out"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    ap.add_argument("--droid", type=Path, nargs="+", required=True)
    ap.add_argument("--reference-free", action="store_true", help="recordings without a reference: distances and disagreement only")
    a = ap.parse_args()
    ref = a.rec / "trajectory.txt"
    P = dict(B3=a.b3, C0=a.c0, **{f"DROID_{k + 1}": p for k, p in enumerate(a.droid)})
    D = [k for k in P if k.startswith("DROID")]
    T = {k: path(p) for k, p in P.items()}
    n = len(T["B3"])
    assert all(len(x) == n for x in T.values()), {k: len(x) for k, x in T.items()}
    out = dict(recording=a.rec.name, frames=n)

    # 1. distances between the paths, no reference
    gap = lambda x, y: S.rms(S.residuals(P[x], P[y]))
    out["distance_mm"] = dict(C0_B3=gap("B3", "C0"), DROID_B3=[gap("B3", k) for k in D], DROID_C0=[gap("C0", k) for k in D], DROID_run1_others=[gap(D[0], k) for k in D[1:]])
    turn = lambda x, y: float(np.sqrt(np.mean(np.degrees((R.from_matrix(T[x][:, :3, :3]).inv() * R.from_matrix(to(T[x], T[y])[:, :3, :3])).magnitude()) ** 2)))
    out["rotation_distance_deg"] = dict(C0_B3=turn("B3", "C0"), DROID_B3=[turn("B3", k) for k in D])
    out["scale_to_B3"] = {k: float(S.E.umeyama(T[k][:, :3, 3], T["B3"][:, :3, 3], True)[0]) for k in ["C0"] + D}

    # 2. frames where B3 and DROID disagree, no reference
    local = np.median([np.linalg.norm(to(T["B3"], T[k])[SPAN:, :3, 3] - T["B3"][SPAN:, :3, 3] - to(T["B3"], T[k])[:-SPAN, :3, 3] + T["B3"][:-SPAN, :3, 3], axis=1) for k in D], axis=0) * 1000
    local = np.pad(local, (SPAN // 2, SPAN - SPAN // 2), mode="edge")  # centred on the span
    far = np.median([np.linalg.norm(to(T["B3"], T[k])[:, :3, 3] - T["B3"][:, :3, 3], axis=1) for k in D], axis=0) * 1000
    flag = local >= np.quantile(local, 1 - FLAG)
    speed = np.r_[np.linalg.norm(steps(T["B3"]), axis=1), 0] * 30 / 1000
    rate = np.r_[np.degrees((R.from_matrix(T["B3"][:-1, :3, :3]).inv() * R.from_matrix(T["B3"][1:, :3, :3])).magnitude()), 0] * 30
    speed[-1], rate[-1] = speed[-2], rate[-2]
    sharp = picture(a.rec)
    assert len(sharp) == n, len(sharp)
    kp, st = features(a.db, n)
    F = dict(sharpness=sharp, keypoints=kp, stereo_matches=st, slowness=-speed, slow_turning=-rate)
    out["disagreement"] = dict(local_median_mm=float(np.median(local)), local_limit_mm=float(local[flag].min()), local_max_mm=float(local.max()), local_max_frame=int(local.argmax()), blocks=runs(flag),
                               far_median_mm=float(np.median(far)), far_max_mm=float(far.max()), far_max_frame=int(far.argmax()), tests={k: shift_test(flag, rank(v)) for k, v in F.items()})
    out["recording_statistics"] = {k: dict(median=float(np.median(v)), minimum=float(v.min()), at=int(v.argmin())) for k, v in dict(sharpness=sharp, keypoints=kp, stereo_matches=st).items()}
    out["recording_statistics"]["speed_m_s"] = dict(median=float(np.median(speed)), maximum=float(speed.max()))

    if not a.reference_free:
        with_reference(out, ref, P, T, D)
    write(a.out, out, n, far, local, flag, sharp, kp, st, speed, rate)


def with_reference(out, ref, P, T, D):
    # 3. DIAGNOSTIC WITH THE REFERENCE: single-frame jumps that neither method sees
    G = path(ref)
    move = {k: np.diff(to(G, T[k])[:, :3, 3], axis=0) * 1000 for k in T}
    mean_droid = np.mean([move[k] for k in D], axis=0)
    g = np.diff(G[:, :3, 3], axis=0) * 1000
    eb, ed = g - move["B3"], g - mean_droid
    nb, nd = np.linalg.norm(eb, axis=1), np.linalg.norm(ed, axis=1)
    both = np.linalg.norm(move["B3"] - mean_droid, axis=1)
    cos = (eb * ed).sum(1) / np.maximum(nb * nd, 1e-9)
    hit = (nb > JUMP_MM) & (nd > JUMP_MM) & (both < AGREE_MM) & (cos > COS)
    out["reference_jumps"] = dict(confirmed=[dict(step=int(k), to_frame=int(k) + 1, against_B3_mm=float(nb[k]), against_DROID_mm=float(nd[k]), between_methods_mm=float(both[k])) for k in np.flatnonzero(hit)],
                                  large_against_one_method_only=[dict(step=int(k), against_B3_mm=float(nb[k]), against_DROID_mm=float(nd[k]), between_methods_mm=float(both[k])) for k in np.flatnonzero(((nb > JUMP_MM) | (nd > JUMP_MM)) & ~hit)],
                                  median_step_difference_mm=dict(B3=float(np.median(nb)), DROID=float(np.median(nd)), between_methods=float(np.median(both))))

    # 4. scores, and how much of them the confirmed jumps explain. The jump is measured with the OTHER method than the one scored.
    out["scores"] = {k: S.score(ref, p) for k, p in P.items()}
    out["common_error_mm"] = S.shared(ref, P[D[0]], P["B3"], False)
    cut = {}
    for k in T:
        e = np.zeros_like(g)
        e[hit] = (ed if k in ("B3", "C0") else eb)[hit]
        G2 = G.copy()
        G2[1:, :3, 3] -= np.cumsum(e, axis=0) / 1000
        cut[k] = float(1000 * np.sqrt(((to(G2, T[k])[:, :3, 3] - G2[:, :3, 3]) ** 2).sum(1).mean()))
    out["diag_rmse_without_the_confirmed_jumps_mm"] = cut


def write(dst, out, n, far, local, flag, sharp, kp, st, speed, rate):
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.with_suffix(".json").write_text(json.dumps(out, indent=1) + "\n")
    with open(dst.with_suffix(".csv"), "w", newline="\n") as f:
        f.write("frame,far_mm,local_mm,flagged,sharpness,keypoints,stereo_matches,speed_m_s,turn_deg_s\n")
        for k in range(n):
            f.write(f"{k},{far[k]:.3f},{local[k]:.3f},{int(flag[k])},{sharp[k]:.1f},{int(kp[k])},{int(st[k])},{speed[k]:.4f},{rate[k]:.2f}\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
