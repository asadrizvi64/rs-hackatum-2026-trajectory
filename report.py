#!/usr/bin/env python3
"""Pitch material: 'what worked, what didn't, results on the test recordings' in one command.

    python report.py --data data --out pitch_assets \
        --stage "raw ORB-SLAM3=work/raw/f_{seq}_run0.txt" \
        --stage "+postprocess=work/runs/{seq}/run0/trajectory.txt" \
        --stage "+ensemble=work/submit/{seq}/trajectory.txt"

Every stage is scored on every GT sequence (seq01-seq10) with the OFFICIAL rules (evaluate.py).
Writes results.csv, results.md (table for slides), ablation.png (two panels: position / rotation),
and per-sequence trajectory plots for the last stage.
"""
import argparse
import csv
from pathlib import Path

import numpy as np

from evaluate import plot, score

INK, INK2, GRID, BLUE = "#191919", "#666666", "#efefef", "#257de0"


def ablation_chart(stages, M, Rdeg, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 11, "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2})
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    for ax, data, title, unit in ((axes[0], M, "Position error (official SCORE)", "m"),
                                  (axes[1], Rdeg, "Orientation error", "deg")):
        means = np.nanmean(data, axis=0)
        x = np.arange(len(stages))
        finite = data[np.isfinite(data)]
        use_log = len(finite) > 0 and finite.max() / max(finite.min(), 1e-9) > 20
        if use_log:   # bars on a log axis misstate magnitude -> dots instead
            ax.scatter(x, means, s=90, color=BLUE, zorder=4)
        else:
            ax.bar(x, means, width=0.5, color=BLUE, zorder=2)
        for j in range(len(stages)):            # per-sequence spread, recessive
            col = data[:, j]
            col = col[np.isfinite(col)]
            ax.scatter(np.full(len(col), x[j]) + np.linspace(-0.12, 0.12, len(col)), col,
                       s=14, color=INK2, alpha=0.55, zorder=3, linewidths=0)
        for j, m in enumerate(means):
            if np.isfinite(m):
                ax.annotate(f"{m:.3f}" if unit == "m" else f"{m:.2f}", (x[j], m), textcoords="offset points",
                            xytext=(0, 9 if use_log else 5), ha="center", color=INK, fontsize=10)
        if use_log:
            ax.set_yscale("log")
            ax.set_ylim(top=np.nanmax(finite) * 3)
        elif len(finite):
            ax.set_ylim(0, np.nanmax(finite) * 1.15)
            unit += ", log scale"
        ax.set_xticks(x, stages, color=INK)
        ax.set_ylabel(f"mean over test recordings [{unit}]", color=INK2)
        ax.set_title(title, color=INK, loc="left", fontsize=12)
        ax.grid(axis="y", color=GRID, zorder=0)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    fig.text(0.01, 0.01, "large marker/bar: mean; small grey dots: individual recordings. Lower is better.", color=INK2, fontsize=9)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, dpi=160)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--stage", action="append", required=True, help='"label=path/with/{seq}/placeholder"')
    ap.add_argument("--out", type=Path, default=Path("pitch_assets"))
    a = ap.parse_args()

    stages = [s.split("=", 1) for s in a.stage]
    seqs = sorted(p.parent.name for p in a.data.glob("*/trajectory.txt"))
    a.out.mkdir(parents=True, exist_ok=True)
    M = np.full((len(seqs), len(stages)), np.nan)
    Rd = np.full_like(M, np.nan)
    rows = []
    for i, s in enumerate(seqs):
        gt = a.data / s / "trajectory.txt"
        for j, (label, pat) in enumerate(stages):
            est = Path(pat.format(seq=s))
            if not est.exists():
                continue
            r = score(gt, est)
            M[i, j], Rd[i, j] = r["score_m"], r["score_rot_deg"]
            rows.append({"seq": s, "stage": label, "score_m": r["score_m"], "rot_deg": r["score_rot_deg"],
                         "sim3_scale": r["sim3_scale"], "coverage": r["coverage"]})
            if j == len(stages) - 1:
                plot(r, a.out / f"traj_{s}.png", f"{s} ({label})")
    with open(a.out / "results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    hdr = "| recording | " + " | ".join(l for l, _ in stages) + " |"
    md = [hdr, "|" + "---|" * (len(stages) + 1)]
    cell = lambda m, r: "–" if not np.isfinite(m) else f"{m:.3f} m / {r:.2f}°"
    for i, s in enumerate(seqs):
        md.append(f"| {s} | " + " | ".join(cell(M[i, j], Rd[i, j]) for j in range(len(stages))) + " |")
    md.append("| **mean** | " + " | ".join(f"**{cell(np.nanmean(M[:, j]), np.nanmean(Rd[:, j]))}**"
                                          for j in range(len(stages))) + " |")
    (a.out / "results.md").write_text("\n".join(md) + "\n")
    ablation_chart([l for l, _ in stages], M, Rd, a.out / "ablation.png")
    print("\n".join(md))
    print(f"\nwrote {a.out}/results.csv, results.md, ablation.png, traj_<seq>.png")


if __name__ == "__main__":
    main()
