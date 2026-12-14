#!/usr/bin/env python3
"""How far can the values of D-CAL be trusted? DIAGNOSTIC THAT USES THE REFERENCE TRAJECTORY.

For each recording, at the values fitted by diag_calibration.py:
  - condition number and correlations of the calibration values, after the 3D points are eliminated
  - formal standard deviation, and how far one-step estimates from separate time blocks and point groups disagree.
    A real camera property is the same in every time block. Values that absorb reference errors are not.
  - transfer: image cost of recording A at its reference poses with the calibration fitted on recording B

    python vggt_bench/diag_calibration_check.py --root D:/runs --data data --out diag/dcal_check.json seq01 seq03 seq06
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import common as C  # noqa: E402
import diag_calibration as Q  # noqa: E402
from vggt_align import umeyama  # noqa: E402

NAMES = ["mount rx", "mount ry", "mount rz", "mount x", "mount y", "mount z", "delay", "right rx", "right ry", "right rz", "right x", "right y", "right z"] + [f"{s} {n}" for s in ("left", "right") for n in ("f", "cx", "cy", "k1", "k2", "p1", "p2")]
CAMERA = list(range(7, Q.N))


def normal_equations(P, p, X, blocks):
    """Reduced system for the calibration values, one per block of observations. Units: Q.UNIT."""
    res = P.project(p, X) - P.uv
    w = 1 / (1 + (res ** 2).sum(1))
    Jx = np.stack([(P.project(p, X + h) - P.uv - res) / 1e-5 for h in 1e-5 * np.eye(3)], 2)
    Jp = np.stack([(P.project(p + 0.01 * Q.UNIT[k] * np.eye(Q.N)[k], X) - P.uv - res) / 0.01 for k in range(Q.N)], 2)
    out = []
    for b in range(blocks.max() + 1):
        m = np.flatnonzero(blocks == b)
        j = P.j[m]
        cut = np.flatnonzero(np.r_[True, np.diff(j) > 0])
        ww, a, x, e = w[m], Jp[m], Jx[m], res[m]
        V = np.add.reduceat(ww[:, None, None] * np.einsum("nik,nil->nkl", x, x), cut) + 1e-3 * np.eye(3)
        gx = np.add.reduceat(ww[:, None] * np.einsum("nik,ni->nk", x, e), cut)
        W = np.add.reduceat(ww[:, None, None] * np.einsum("nik,nil->nkl", a, x), cut)
        WV = np.einsum("nkl,nlm->nkm", W, np.linalg.inv(V))
        A = np.einsum("n,nik,nil->kl", ww, a, a, optimize=True) - np.einsum("nkl,nml->km", WV, W)
        g = np.einsum("n,nik,ni->k", ww, a, e, optimize=True) - np.einsum("nkl,nl->k", WV, gx)
        out.append((A, g, float((ww * (e ** 2).sum(1)).sum() / (2 * len(m)))))
    return out


def steps(eqs):
    return np.array([np.linalg.solve(A + 1e-9 * np.trace(A) * np.eye(Q.N), -g) for A, g, _ in eqs])


def disagreement(eqs):
    """Scatter of the estimates from separate blocks, divided by the scatter expected from their formal errors. 1 = consistent."""
    st = steps(eqs)
    sd = np.array([np.sqrt(np.diag(np.linalg.inv(A + 1e-9 * np.trace(A) * np.eye(Q.N))) * v) for A, _, v in eqs])
    w = 1 / sd ** 2
    mean = (w * st).sum(0) / w.sum(0)
    return np.sqrt((w * (st - mean) ** 2).sum(0) / (len(eqs) - 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("seqs", nargs="+")
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--every", type=int, default=4)
    a = ap.parse_args()
    S, fit = {}, {}
    for s in a.seqs:
        raw, _ = C.load_timestamps(a.data / s / "timestamps.csv")
        V, G = C.load_trajectory(a.root / f"b/dev1_B2_{s}/trajectory_registered.txt")[1], C.load_trajectory(a.data / s / "trajectory.txt")[1]
        f, r, j, uv, X, K, right = Q.gather(a.root / f"db/{s}.db", V, a.every)
        keep = f >= 45
        size = np.bincount(j[keep], minlength=len(X))
        keep &= size[j] >= 4
        _, j = np.unique(j[keep], return_inverse=True)
        g, t, _ = umeyama(V[45:, :3, 3], G[45:, :3, 3], False)
        P = Q.Problem((f[keep], r[keep], j, uv[keep], g.apply(X[size >= 4]) + t, K, right), np.asarray(raw, float), G)
        fit[s] = np.load(a.root / f"diag/dcal_{s}/calibration_from_reference.npy")
        S[s] = P
        print(s, len(j), "observations", flush=True)
    report = {}
    for s, P in S.items():
        _, X, _, _ = P.fit([], fit[s], P.X0)
        A, g, var = normal_equations(P, fit[s], X, np.zeros(len(P.j), int))[0]
        cov = np.linalg.inv(A + 1e-12 * np.trace(A) * np.eye(Q.N)) * var
        sd = np.sqrt(np.diag(cov))
        corr = cov / np.outer(sd, sd)
        unit = np.sqrt(np.diag(A))
        eig = np.linalg.eigvalsh(A / np.outer(unit, unit))
        pairs = sorted(((abs(corr[i, k]), NAMES[i], NAMES[k], round(float(corr[i, k]), 3)) for i in range(Q.N) for k in range(i)), reverse=True)[:10]
        blocks = np.clip((P.f - 45) // 112, 0, 4)
        order = np.lexsort((P.f, P.j))
        assert (np.diff(P.j[order]) >= 0).all()
        st, sp = disagreement(normal_equations(P, fit[s], X, blocks)), disagreement(normal_equations(P, fit[s], X, P.j % 5))
        report[s] = {"condition_number": float(eig[-1] / eig[0]), "strongest_correlations": [x[1:] for x in pairs],
                     "values": {n: {"fitted": round(float(fit[s][k] / Q.UNIT[k]), 3), "formal_sd": round(float(sd[k]), 3), "disagreement_time_blocks": round(float(st[k]), 2), "disagreement_point_groups": round(float(sp[k]), 2)} for k, n in enumerate(NAMES)}}
        print(f"\n== {s}: condition number {report[s]['condition_number']:.1e}; strongest correlations {report[s]['strongest_correlations'][:6]}\n   value (unit: px, 1e-3, 1e-4 rad, 0.1 mm): fitted / formal sd / disagreement between time blocks / between point groups (1 = as expected)")
        for n, v in report[s]["values"].items():
            print(f"   {n:10s} {v['fitted']:8.2f} {v['formal_sd']:7.2f} {v['disagreement_time_blocks']:8.2f} {v['disagreement_point_groups']:7.2f}", flush=True)
    print("\ncost per observation at the reference poses; rows: recording, columns: source of the camera calibration (mounting and delay refitted)")
    report["transfer"] = {}
    for s, P in S.items():
        row = {}
        for src in ["none", *fit]:
            p = np.zeros(Q.N)
            p[:7] = fit[s][:7]
            if src != "none":
                p[CAMERA] = fit[src][CAMERA]
            _, _, e, c = P.fit(list(range(7)), p, P.X0)
            row[src] = round(c / len(e), 5)
        report["transfer"][s] = row
        print("  ", s, row, flush=True)
    a.out.write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
