#!/usr/bin/env python3
"""T5: give a recording its scale through the rigid scene that all recordings share.

  anchor   one development recording: its scene points and its scale factor against its reference (frames 45 and later)
  apply    any recording: compare the size of its scene with the anchors and scale its trajectory. Uses no reference.

    python vggt_bench/scene_scale.py anchor --db seq01.db --traj B3_seq01.txt --ref data/seq01/trajectory.txt --out anchors/seq01.npz
    python vggt_bench/scene_scale.py apply --db new.db --traj B3_new.txt --anchors anchors/*.npz --out scaled.txt

Settings are fixed here and in scene_map.py (views, angle, descriptor and distance limits). An anchor counts if at least
MIN_POINTS scene points agree. If no anchor counts, or the factor is further than MAX_CHANGE from 1, the mean factor of
the anchors is used instead and the report says so.
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import common as C  # noqa: E402
import scene_map as M  # noqa: E402
from vggt_align import umeyama  # noqa: E402

MIN_POINTS, MAX_CHANGE = 100, 0.02


def scene_points(db, traj, cache=None):
    if cache is not None:
        return M.cloud(db, C.load_trajectory(traj)[1], cache)
    with tempfile.TemporaryDirectory() as d:
        return M.cloud(db, C.load_trajectory(traj)[1], Path(d) / "cloud.npz")


def factor(target, anchors):
    """anchors: {name: (cloud, scale factor)}. Returns the factor for the target and a report."""
    rows = []
    for name, (cl, k) in anchors.items():
        try:
            i, j, *_ = M.match(cl, target)
        except Exception as e:  # too few matches for a transform
            rows.append(dict(anchor=name, points=0, error=repr(e)))
            continue
        row = dict(anchor=name, points=len(i), anchor_factor=round(float(k), 6))
        if len(i) >= MIN_POINTS:
            size = M.size_ratio(cl["X"][i], target["X"][j])  # size of the scene in the target / in the anchor
            row |= dict(size_ratio=round(size, 6), factor=round(float(k / size), 6))
        rows.append(row)
    f = [r["factor"] for r in rows if "factor" in r]
    plain = float(np.mean([k for _, k in anchors.values()]))
    use = bool(f) and abs(np.mean(f) - 1) <= MAX_CHANGE
    return (float(np.mean(f)) if use else plain), dict(factor=round(float(np.mean(f)) if use else plain, 6), source="scene" if use else "mean of the anchors", spread=round(float(np.std(f)), 6) if f else None, plain_factor=round(plain, 6), anchors=rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=("anchor", "apply"))
    for k in ("db", "traj", "out"):
        ap.add_argument(f"--{k}", type=Path, required=True)
    ap.add_argument("--ref", type=Path, help="anchor only: reference trajectory")
    ap.add_argument("--anchors", type=Path, nargs="+")
    a = ap.parse_args()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    cl = scene_points(a.db, a.traj)
    T = C.load_trajectory(a.traj)[1]
    if a.step == "anchor":
        k = umeyama(T[M.FIRST:, :3, 3], C.load_trajectory(a.ref)[1][M.FIRST:, :3, 3], True)[2]
        np.savez(a.out, X=cl["X"], F=cl["F"], scale=k)
        print(f"{a.out.stem}: {len(cl['X'])} scene points, scale factor {k:.6f}")
        return
    anchors = {}
    for f in a.anchors:
        with np.load(f) as z:
            anchors[f.stem] = (dict(X=z["X"], F=z["F"]), float(z["scale"]))
    k, report = factor(cl, anchors)
    T[:, :3, 3] *= k
    C.write_trajectory(a.out, [line.split()[0] for line in a.traj.read_text().splitlines() if line.strip() and not line.startswith("#")], T)
    a.out.with_suffix(".json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == "__main__":
    main()
