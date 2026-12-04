#!/usr/bin/env python3
"""Figure for radar_stitching_sim.py output: four focused images + focus-vs-error curve."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

INK, MUTED, GRID = "#1f2328", "#59636e", "#d0d7de"
SERIES, V3C, V1C = "#2a6fdb", "#2a6fdb", "#c2410c"
SEQ = LinearSegmentedColormap.from_list("seq", ["#ffffff", "#bcd3f5", "#2a6fdb", "#0b2a5b"])

src = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sims")
out = Path(sys.argv[2] if len(sys.argv) > 2 else src / "radar_stitching.png")
z = np.load(src / "radar_sim.npz"); d = json.load(open(src / "radar_sim.json"))
sweep = z["sweep"]
names, st, lam = d["names"], d["stats"], d["lambda_mm"]
c = np.array(d["center"])
ext = [1e3 * (z["xs"][0] - c[0]), 1e3 * (z["xs"][-1] - c[0]), 1e3 * (z["ys"][0] - c[1]), 1e3 * (z["ys"][-1] - c[1])]
ref = z["img0"].max()

plt.rcParams.update({"font.size": 10, "text.color": INK, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID})
fig = plt.figure(figsize=(8.4, 11.2))
gs = fig.add_gridspec(3, 2, height_ratios=[1, 1, 0.85], hspace=0.42, wspace=0.12)
titles = ["Perfect poses", "Our v3 poses", "Our v1 poses", "Smooth 5 mm error (synthetic)"]
for i, name in enumerate(names):
    ax = fig.add_subplot(gs[i // 2, i % 2])
    ax.imshow(z[f"img{i}"] / ref, cmap=SEQ, vmin=0, vmax=1, extent=ext, origin="lower")
    s = st[name]
    sub = ("reference" if i == 0 else
           f"error {s['pos_rmse_mm']:.2f} mm, along line of sight {s['range_rmse_mm']:.2f} mm\n"
           f"focus {100 * s['focus']:.0f}% of perfect")
    ax.set_title(f"{titles[i]}\n{sub}", fontsize=9.5, loc="left", color=INK)
    ax.set_xticks([-50, 0, 50]); ax.set_yticks([-50, 0, 50])
    if i % 2 == 0: ax.set_ylabel("mm")
    if i // 2 == 1: ax.set_xlabel("mm")

ax = fig.add_subplot(gs[2, :])
ax.plot(sweep[:, 1], 100 * sweep[:, 2], color=SERIES, lw=2)
ax.axvline(lam / 4, color=MUTED, ls="--", lw=1)
ax.text(lam / 4 + 0.04, 95, f"λ/4 = {lam / 4:.2f} mm", color=MUTED, fontsize=9, va="top")
for name, col, lab in ((names[1], V3C, "v3"), (names[2], V1C, "v1")):
    x = st[name]["range_rmse_mm"]; y = 100 * st[name]["focus"]   # measured, not read off the curve
    ax.plot(x, y, "o", ms=9, color=col, mec="white", mew=2, zorder=5)
    ax.annotate(f"our {lab}", (x, y), xytext=(-10, -14) if lab == "v3" else (-10, 8),
                textcoords="offset points", color=INK, fontsize=9, ha="right")
ax.set_xlabel("pose error along the radar's line of sight, RMS (mm)")
ax.set_ylabel("focus, % of perfect")
ax.set_ylim(0, 105); ax.set_xlim(0, sweep[:, 1].max())
ax.grid(color=GRID, lw=0.6); ax.set_axisbelow(True)
for sp in ("top", "right"): ax.spines[sp].set_visible(False)
ax.set_title("Focus vs pose error (line: our real v3 error pattern scaled ×0–5; dots: measured)\n"
             "focus = mean of the brightest 1% of pixels, relative to perfect poses", fontsize=9.5, loc="left")

fig.suptitle("Simulated 72–80 GHz handheld radar on the real seq02 path\n"
             "same echoes, focused with different poses (target plane 40 cm away)",
             fontsize=11.5, x=0.06, ha="left", y=0.985)
fig.savefig(out, dpi=150, bbox_inches="tight", facecolor="white")
print(out)
