#!/usr/bin/env python3
"""Animated replay: ground truth vs our estimate on one recording, error magnified.

    python sims/replay_animation.py --gt data/seq02/trajectory.txt --est work/seq02/v3.txt \
        --out sims/out/replay_seq02.gif --mag 50
"""
import argparse
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.animation import FuncAnimation, PillowWriter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
import ref_scorer as RS  # noqa: E402

INK, MUTED, GRID = "#1f2328", "#59636e", "#d0d7de"
GTC, ESTC, ERRC = "#8c959f", "#2a6fdb", "#c2410c"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gt", required=True); ap.add_argument("--est", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--mag", type=float, default=50)
    ap.add_argument("--step", type=int, default=4); ap.add_argument("--label", default="seq02, v3")
    a = ap.parse_args()

    tg, pg, _ = RS.read_traj(a.gt); te, pe, _ = RS.read_traj(a.est)
    idx, _ = RS.carry_forward(tg, te)
    _, Ra, ta = RS.horn(pe[idx], pg)
    pa = pe[idx] @ Ra.T + ta                         # official rigid alignment
    e = pa - pg; en = 1e3 * np.linalg.norm(e, axis=1)
    t = (tg - tg[0]) / 1000
    G, E = 1e3 * (pg - pg.mean(0)), 1e3 * (pg - pg.mean(0) + a.mag * e)   # mm, error magnified
    frames = range(0, len(t), a.step)

    plt.rcParams.update({"font.size": 10, "text.color": INK, "axes.labelcolor": INK,
                         "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID})
    fig = plt.figure(figsize=(7.2, 8.4))
    gs = fig.add_gridspec(2, 1, height_ratios=[2.2, 1], hspace=0.32)
    ax = fig.add_subplot(gs[0]); bx = fig.add_subplot(gs[1])

    ax.plot(G[:, 0], G[:, 1], color=GTC, lw=1, alpha=0.5)
    ax.set_aspect("equal"); ax.grid(color=GRID, lw=0.6); ax.set_axisbelow(True)
    pad = 25
    lo = np.percentile(E, 1, axis=0); hi = np.percentile(E, 99, axis=0)
    ax.set_xlim(min(G[:, 0].min(), lo[0]) - pad, max(G[:, 0].max(), hi[0]) + pad)
    ax.set_ylim(min(G[:, 1].min(), lo[1]) - pad, max(G[:, 1].max(), hi[1]) + pad + 40)
    ax.set_xlabel("x (mm)"); ax.set_ylabel("y (mm)")
    for sp in ("top", "right"): ax.spines[sp].set_visible(False)
    trail_g, = ax.plot([], [], color=INK, lw=1.8, label="ground truth")
    trail_e, = ax.plot([], [], color=ESTC, lw=1.4, alpha=0.8, label=f"our estimate, error ×{a.mag:g} (last 0.7 s)")
    link, = ax.plot([], [], color=ERRC, lw=2)
    dot_g, = ax.plot([], [], "o", color=INK, ms=6)
    dot_e, = ax.plot([], [], "o", color=ESTC, ms=6, mec="white", mew=1.5)
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    ttl = ax.set_title("", loc="left", fontsize=10)

    bx.plot(t, en, color=ERRC, lw=1, alpha=0.35)
    bx.axhline(np.sqrt(np.mean(en ** 2)), color=MUTED, ls="--", lw=1)
    bx.text(0.3, max(4, en.max() * 1.1) * 0.93, f"dashed: RMSE {np.sqrt(np.mean(en ** 2)):.2f} mm",
            ha="left", va="top", color=MUTED, fontsize=9)
    err_line, = bx.plot([], [], color=ERRC, lw=1.6)
    cur, = bx.plot([], [], "o", color=ERRC, ms=5)
    bx.set_xlim(0, t[-1]); bx.set_ylim(0, max(4, en.max() * 1.1))
    bx.set_xlabel("time (s)"); bx.set_ylabel("position error (mm)")
    bx.grid(color=GRID, lw=0.6); bx.set_axisbelow(True)
    for sp in ("top", "right"): bx.spines[sp].set_visible(False)
    fig.suptitle(f"Handheld camera replay ({a.label}), top-down view\n"
                 f"red bar = our error at this frame, magnified ×{a.mag:g}", x=0.06, ha="left", fontsize=11)

    def draw(k):
        k0 = max(0, k - 20)
        trail_g.set_data(G[:k + 1, 0], G[:k + 1, 1]); trail_e.set_data(E[k0:k + 1, 0], E[k0:k + 1, 1])
        link.set_data([G[k, 0], E[k, 0]], [G[k, 1], E[k, 1]])
        dot_g.set_data([G[k, 0]], [G[k, 1]]); dot_e.set_data([E[k, 0]], [E[k, 1]])
        err_line.set_data(t[:k + 1], en[:k + 1]); cur.set_data([t[k]], [en[k]])
        ttl.set_text(f"t = {t[k]:4.1f} s    error now {en[k]:.2f} mm")
        return trail_g, trail_e, link, dot_g, dot_e, err_line, cur, ttl

    anim = FuncAnimation(fig, draw, frames=frames, blit=False)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    fps = max(1, round(30 / a.step))
    if a.out.endswith(".gif"):
        anim.save(a.out, writer=PillowWriter(fps=fps), dpi=80)
    else:
        anim.save(a.out, fps=fps, dpi=110, extra_args=["-vcodec", "libx264", "-pix_fmt", "yuv420p"])
    draw(len(t) - 1); fig.savefig(Path(a.out).with_suffix(".png"), dpi=110, facecolor="white")
    print(a.out)


if __name__ == "__main__":
    main()
