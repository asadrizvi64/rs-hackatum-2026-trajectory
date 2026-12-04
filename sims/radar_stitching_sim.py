#!/usr/bin/env python3
"""Patch + pose = image: what our pose accuracy means for a handheld 77 GHz radar.

A monostatic stepped-frequency radar (72-80 GHz) rides on the camera along the REAL
ground-truth handheld path of one recording. It images a hidden test pattern 40 cm in front.
The raw echoes are generated with the true antenna positions; the image is then focused
(backprojection) using different pose estimates:

    perfect poses | our v3 poses | our v1 poses | smooth 5 mm error (synthetic)

Only the line-of-sight component of a position error matters: a range error dr shifts the
echo phase by 4*pi*dr/lambda, so dr = lambda/4 ~ 1 mm is already a 180 deg phase error.

    python sims/radar_stitching_sim.py --gt data/seq02/trajectory.txt \
        --v1 work/seq02/v1.txt --v3 work/seq02/v3.txt --out sims/out
"""
import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
import ref_scorer as RS  # noqa: E402

C0 = 299_792_458.0
FREQS = np.linspace(72e9, 80e9, 32)
LAM = C0 / 76e9


def aligned_positions(gt, est):
    """Estimate positions after the official rigid alignment onto GT (same frames)."""
    tg, pg, _ = RS.read_traj(gt)
    te, pe, _ = RS.read_traj(est)
    idx, _ = RS.carry_forward(tg, te)
    _, Ra, ta = RS.horn(pe[idx], pg)
    return pe[idx] @ Ra.T + ta


def scene(center):
    """Hidden test pattern on a plane: a coin-sized ring, a wire, a dot grid, a close pair."""
    cx, cy, cz = center
    pts = []
    for a in np.linspace(0, 2 * np.pi, 24, endpoint=False):           # 24 mm ring
        pts.append((cx - 0.030 + 0.012 * np.cos(a), cy + 0.020 + 0.012 * np.sin(a)))
    for s in np.linspace(-0.035, 0.035, 15):                            # 7 cm wire
        pts.append((cx + 0.020 + 0.3 * s, cy + 0.020 + s))
    for i in range(3):                                                  # 3x3 grid, 6 mm pitch
        for j in range(3):
            pts.append((cx - 0.036 + 0.006 * i, cy - 0.036 + 0.006 * j))
    pts += [(cx + 0.025, cy - 0.030), (cx + 0.029, cy - 0.030)]         # pair 4 mm apart
    pts = np.array(pts)
    return np.column_stack([pts, np.full(len(pts), cz)])


def echoes(ant, targets):
    """s[p, f] = sum_t exp(-j 4 pi f |p - x_t| / c)."""
    d = np.linalg.norm(ant[:, None, :] - targets[None, :, :], axis=2)      # P x T
    k = 4 * np.pi * FREQS / C0
    return np.exp(-1j * d[:, :, None] * k[None, None, :]).sum(1)           # P x F


def backproject(sig, ant, grid):
    """I(x) = sum_p sum_f s[p,f] exp(+j 4 pi f |p_hat - x| / c), chunked over poses."""
    k = 4 * np.pi * FREQS / C0
    dk = k[1] - k[0]
    img = np.zeros(len(grid), complex)
    for a in range(0, len(ant), 40):
        d = np.linalg.norm(ant[a:a + 40, None, :] - grid[None], axis=2)    # p x G
        ph = np.exp(1j * k[0] * d); step = np.exp(1j * dk * d)
        for f in range(len(FREQS)):
            img += (sig[a:a + 40, f, None] * ph).sum(0)
            ph *= step
    return img


def focus(img):
    """Mean of the brightest 1% of pixels: how much energy still lands in sharp spots."""
    v = np.sort(np.abs(img).ravel())
    return v[-max(1, len(v) // 100):].mean()


def smooth_error(n, rms, seed=0):
    """Low-frequency 3D error with a given RMS (like VIO drift, not jitter)."""
    rng = np.random.default_rng(seed)
    w = np.cumsum(rng.normal(size=(n, 3)), 0)
    w -= np.linspace(0, 1, n)[:, None] * (w[-1] - w[0]) + w[0]
    w -= w.mean(0)
    return w * rms / np.sqrt(np.mean(np.sum(w ** 2, 1)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gt", required=True); ap.add_argument("--v1", required=True)
    ap.add_argument("--v3", required=True); ap.add_argument("--out", default="sims/out")
    ap.add_argument("--depth", type=float, default=0.40, help="target plane distance in m")
    ap.add_argument("--px", type=int, default=161)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

    _, p_true, _ = RS.read_traj(a.gt)
    center = np.array([*p_true[:, :2].mean(0), p_true[:, 2].mean() + a.depth])
    tg = scene(center)
    sig = echoes(p_true, tg)

    xs = np.linspace(center[0] - 0.06, center[0] + 0.06, a.px)
    ys = np.linspace(center[1] - 0.06, center[1] + 0.06, a.px)
    X, Y = np.meshgrid(xs, ys)
    grid = np.column_stack([X.ravel(), Y.ravel(), np.full(X.size, center[2])])

    cases = {
        "perfect poses": p_true,
        "our v3 poses": aligned_positions(a.gt, a.v3),
        "our v1 poses": aligned_positions(a.gt, a.v1),
        "smooth 5 mm error\n(synthetic, VIO-like)": p_true + smooth_error(len(p_true), 5e-3),
    }
    imgs, stats = {}, {}
    for name, ant in cases.items():
        img = np.abs(backproject(sig, ant, grid)).reshape(X.shape)
        imgs[name] = img
        err = np.linalg.norm(ant - p_true, axis=1)
        # line-of-sight error to the scene centre is what costs phase
        los = (p_true - center) / np.linalg.norm(p_true - center, axis=1, keepdims=True)
        dr = np.sum((ant - p_true) * los, 1)
        stats[name] = {"pos_rmse_mm": 1e3 * np.sqrt(np.mean(err ** 2)),
                       "range_rmse_mm": 1e3 * np.sqrt(np.mean(dr ** 2)),
                       "phase_rms_deg": np.degrees(np.sqrt(np.mean((4 * np.pi * dr / LAM) ** 2)))}
        print(f"{name.splitlines()[0]:<22} pos {stats[name]['pos_rmse_mm']:.2f} mm, "
              f"line-of-sight {stats[name]['range_rmse_mm']:.2f} mm, phase {stats[name]['phase_rms_deg']:.0f} deg")
    ref = imgs["perfect poses"]
    for name, img in imgs.items():
        stats[name]["focus"] = focus(img) / focus(ref)
        stats[name]["corr"] = float(np.corrcoef(img.ravel(), ref.ravel())[0, 1])

    # focus vs error size: scale OUR real v3 error pattern by 0..5, same grid and metric as the panels
    e3 = cases["our v3 poses"] - p_true
    los = (p_true - center) / np.linalg.norm(p_true - center, axis=1, keepdims=True)
    sweep = []
    for s in np.linspace(0, 5, 26):
        e = s * e3
        img = np.abs(backproject(sig, p_true + e, grid))
        sweep.append((1e3 * np.sqrt(np.mean(np.sum(e ** 2, 1))),
                      1e3 * np.sqrt(np.mean(np.sum(e * los, 1) ** 2)), focus(img) / focus(ref)))
    np.savez(out / "radar_sim.npz", xs=xs, ys=ys, targets=tg, sweep=np.array(sweep),
             **{f"img{i}": v for i, v in enumerate(imgs.values())})
    import json
    json.dump({"names": list(imgs), "stats": stats, "lambda_mm": LAM * 1e3, "center": center.tolist()},
              open(out / "radar_sim.json", "w"), indent=1)


if __name__ == "__main__":
    main()
